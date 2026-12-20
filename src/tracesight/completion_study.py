"""Freeze eligible attempts before deliberately hiding reviewed completion logs."""

from collections import Counter

from .matched import matched_report
from .pipeline import diagnose
from .resolve import resolve


def predict_pair(
    case, reviews, attempts, scorer, *, weight, reference, normal=None, **budget
):
    """A retry outside the model must not enter the intervention."""
    attempts, reviews = tuple(attempts), tuple(reviews)
    scopes = {spec.scope for spec in attempts}
    witnesses = [
        r.witness
        for r in resolve(case, reviews)
        if r.witness and r.witness.scope in scopes
    ]
    if not scopes or scopes != {w.scope for w in witnesses}:
        return {"excluded": "unverified_attempt"}
    mask = sorted(w.source for w in witnesses if w.event == "operation_succeeded")
    if not mask:
        return {"excluded": "no_reviewed_completion"}
    outputs = {}
    for name, hidden in (("original", ()), ("masked", mask)):
        outputs[name] = diagnose(
            case,
            reviews,
            attempts,
            scorer,
            normal=normal,
            compare=True,
            history_policy="progress_fraction_v1",
            history_weight=weight,
            weight_reference=reference,
            masked_sources=hidden,
            **budget,
        )
    return outputs


def evaluate_pairs(pairs, labels):
    """Return only aggregates. Blocked cases never silently vanish from screening counts."""
    if pairs.keys() != labels.keys():
        raise ValueError("All screened cases must be accounted for")
    excluded = Counter(row["excluded"] for row in pairs.values() if "excluded" in row)
    eligible = {key: row for key, row in pairs.items() if "excluded" not in row}
    result = {
        "screened": len(pairs),
        "excluded": dict(excluded),
        "eligible": len(eligible),
    }
    if not eligible:
        return result | {"status": "inconclusive"}
    for pair in eligible.values():
        before, after = pair["original"], pair["masked"]
        for key in (
            "scope",
            "candidates",
            "file_hashes",
            "normal_hashes",
            "scorer_sha256",
            "history_weight",
            "history_policy",
            "budgets",
        ):
            if before.get(key) != after.get(key):
                raise ValueError(f"Paired intervention changed {key}")
        if before["masked_log_count"] or not after["masked_log_count"]:
            raise ValueError("Expected an original and a completion intervention")
        if before["masked_span_count"] or after["masked_span_count"]:
            raise ValueError("Unexpected span intervention")
    if len({p["original"]["history_weight"] for p in eligible.values()}) != 1:
        raise ValueError("Evaluate each weight separately")
    for variant in ("original", "masked"):
        result[variant] = matched_report(
            {key: row[variant] for key, row in eligible.items()},
            {key: labels[key] for key in eligible},
        )
    return result
