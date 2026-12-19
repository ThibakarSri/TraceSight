"""Observation-aware diagnosis with an explicit semantic gate."""
from collections import Counter
from dataclasses import replace
from time import perf_counter

from .features import extract
from .history import compile_case
from .inference import infer
from .integration import with_learned_scores
from .resolve import resolve


def diagnose(case, reviews, attempts, scorer, *, terms=(), term_sources=None,
             history_weight, weight_reference, masked_sources=(), **budget):
    """Use fixed candidates and scorer for each variant.

    The caller freezes eligible scopes before masking. No reviewed attempt
    means no history-based diagnosis; observed-only scores are not certificates.
    """
    start = perf_counter()
    reviews, attempts = tuple(reviews), tuple(attempts)
    full_witnesses = [r.witness for r in resolve(case, reviews) if r.witness]
    scopes = {a.scope for a in attempts}
    eligible = any(w.scope in scopes for w in full_witnesses)
    mask = set(masked_sources)
    if not mask <= {r.source for r in case.logs}:
        raise ValueError('Mask references unknown log source')
    surviving = replace(case, logs=tuple(r for r in case.logs if r.source not in mask))
    features = extract(surviving)
    scores = scorer.predict(features)
    report = dict(candidates=list(case.candidates), file_hashes=list(case.hashes),
                  scorer_sha256=scorer.digest(),
                  surviving_log_count=len(surviving.logs), masked_log_count=len(mask),
                  observed_scores=scores,
                  resolution_counts=dict(Counter(r.reason for r in resolve(surviving, reviews))))
    if not eligible:
        return report | dict(status='semantic_gate_blocked', stable_first=[], complete=False,
                             elapsed_seconds=perf_counter()-start)
    problem = compile_case(surviving, reviews, attempts, scores, base_reference=scorer.digest(),
                           terms=terms, term_sources=term_sources)
    problem = with_learned_scores(problem, scores, scorer_reference=scorer.digest(),
                                  history_weight=history_weight, weight_reference=weight_reference)
    result = infer(problem, **budget)
    return report | result | dict(elapsed_seconds=perf_counter()-start)


def diagnose_config(directory, config, scorer_payload, **budget):
    """Strict configuration schema; review and model inputs are private."""
    from .telemetry import load_case
    from .resolve import Review
    from .history import AttemptSpec
    from .witnesses import Scope
    from .model import Term
    from .scoring import FrozenScorer
    required = {'system', 'inventory', 'reviews', 'attempts', 'terms',
                'term_sources', 'history_weight', 'weight_reference'}
    if set(config) != required:
        raise ValueError('Unexpected/missing diagnosis configuration fields')
    case = load_case(directory, config['system'], topology=config['inventory'])
    reviews = [Review(**r) for r in config['reviews']]
    attempts = [AttemptSpec(Scope(**a['scope']), a['identity_reference'], a['stage_order_reference'])
                for a in config['attempts']]
    terms = [Term(t['service'], tuple(tuple(x) for x in t['when']), t['value'], tuple(t['sources']))
             for t in config['terms']]
    return diagnose(case, reviews, attempts, FrozenScorer.from_payload(scorer_payload),
                    terms=terms, term_sources=config['term_sources'],
                    history_weight=config['history_weight'], weight_reference=config['weight_reference'],
                    **budget)
