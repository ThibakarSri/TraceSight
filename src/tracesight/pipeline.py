"""Observation-aware diagnosis with an explicit semantic gate."""

from collections import Counter
from dataclasses import replace
from time import perf_counter

from .comparators import compare_histories
from .features import extract
from .history import compile_case, progress_terms
from .inference import infer
from .integration import with_learned_scores
from .resolve import resolve
from .sensitivity import sweep
from .window_features import paired_features


def diagnose(
    case,
    reviews,
    attempts,
    scorer,
    *,
    terms=(),
    term_sources=None,
    history_weight,
    weight_reference,
    history_policy="explicit",
    compare=False,
    weight_grid=None,
    masked_sources=(),
    masked_spans=(),
    normal=None,
    **budget,
):
    """Use fixed candidates and scorer for each variant.

    The caller freezes eligible scopes before masking. No reviewed attempt
    means no history-based diagnosis; observed-only scores are not certificates.
    """
    start = perf_counter()
    reviews, attempts = tuple(reviews), tuple(attempts)
    full_witnesses = [r.witness for r in resolve(case, reviews) if r.witness]
    scopes = {a.scope for a in attempts}
    reviewed = {w.scope for w in full_witnesses}
    if history_policy not in {"explicit", "progress_fraction_v1"}:
        raise ValueError("Unknown history policy")
    if history_policy != "explicit" and (terms or term_sources):
        raise ValueError("Generated and explicit terms cannot be combined")
    eligible = bool(scopes & reviewed)
    if history_policy == "progress_fraction_v1":
        eligible = eligible and scopes <= reviewed
        if eligible:
            terms, term_sources = progress_terms(attempts)
    mask = set(masked_sources)
    if not mask <= {r.source for r in case.logs}:
        raise ValueError("Mask references unknown log source")
    span_mask = set(masked_spans)
    if not span_mask <= {r.source for r in case.spans}:
        raise ValueError("Mask references unknown span source")
    # Freeze the original candidate universe and quarantine any previously conflicted key.
    surviving = replace(
        case,
        logs=tuple(r for r in case.logs if r.source not in mask),
        spans=tuple(r for r in case.spans if r.source not in span_mask),
    )
    features = extract(surviving) if normal is None else paired_features(surviving, normal)
    explanations = scorer.explain(features)
    scores = {s: detail["score"] for s, detail in explanations.items()}
    report = {
        "candidates": list(case.candidates),
        "history_policy": history_policy,
        "history_weight": history_weight,
        "file_hashes": list(case.hashes),
        "scorer_sha256": scorer.digest(),
        "surviving_log_count": len(surviving.logs),
        "masked_log_count": len(mask),
        "masked_span_count": len(span_mask),
        "observed_scores": scores,
        "observed_explanations": explanations,
        "resolution_counts": dict(Counter(r.reason for r in resolve(surviving, reviews))),
    }
    if normal is not None:
        report["normal_hashes"] = list(normal.hashes)
    if not eligible:
        return report | {
            "status": "semantic_gate_blocked",
            "stable_first": [],
            "complete": False,
            "elapsed_seconds": perf_counter() - start,
        }
    problem = compile_case(
        surviving,
        reviews,
        attempts,
        scores,
        base_reference=scorer.digest(),
        terms=terms,
        term_sources=term_sources,
    )
    if weight_grid is not None:
        report["weight_sensitivity"] = sweep(problem, weight_grid, **budget)
    problem = with_learned_scores(
        problem,
        scores,
        scorer_reference=scorer.digest(),
        history_weight=history_weight,
        weight_reference=weight_reference,
    )
    if compare:
        witnesses = [
            r.witness
            for r in resolve(surviving, reviews)
            if r.witness and r.witness.scope in scopes
        ]
        result, report["controls"] = compare_histories(problem, features, witnesses, **budget)
    else:
        result = infer(problem, **budget)
    return report | result | {"elapsed_seconds": perf_counter() - start}


def diagnose_config(directory, config, scorer_payload, **budget):
    """Strict configuration schema; review and model inputs are private."""
    from .history import AttemptSpec
    from .model import Term
    from .resolve import Review
    from .scoring import FrozenScorer
    from .telemetry import load_case
    from .witnesses import Scope

    required = {
        "system",
        "inventory",
        "reviews",
        "attempts",
        "terms",
        "term_sources",
        "history_weight",
        "weight_reference",
    }
    if set(config) - {"history_policy"} != required:
        raise ValueError("Unexpected/missing diagnosis configuration fields")
    scorer = FrozenScorer.from_payload(scorer_payload)
    normal = None
    inventory = set(config["inventory"])
    if scorer.schema == "tracesight-window-lr-v2":
        normal = load_case(directory, config["system"], window="normal")
        inventory.update(normal.candidates)
    case = load_case(directory, config["system"], topology=inventory)
    reviews = [Review(**r) for r in config["reviews"]]
    attempts = [
        AttemptSpec(Scope(**a["scope"]), a["identity_reference"], a["stage_order_reference"])
        for a in config["attempts"]
    ]
    terms = [
        Term(t["service"], tuple(tuple(x) for x in t["when"]), t["value"], tuple(t["sources"]))
        for t in config["terms"]
    ]
    return diagnose(
        case,
        reviews,
        attempts,
        scorer,
        normal=normal,
        terms=terms,
        term_sources=config["term_sources"],
        history_policy=config.get("history_policy", "explicit"),
        history_weight=config["history_weight"],
        weight_reference=config["weight_reference"],
        **budget,
    )
