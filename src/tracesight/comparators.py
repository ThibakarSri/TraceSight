"""Matched development controls. Each method receives the same candidate universe."""

from dataclasses import replace
from math import isfinite

from .inference import infer
from .model import Problem


def error_scores(features):
    """Fixed mean of two error indicators. Unavailable rates contribute zero."""
    return {
        service: ((row["log_error_rate"] or 0) + (row["span_error_rate"] or 0)) / 2
        for service, row in features.items()
    }


def _decision(shortlist):
    firm = len(shortlist) == 1
    return {
        "status": "stable" if firm else "ambiguous",
        "stable_first": shortlist if firm else [],
        "undominated_candidates": shortlist,
        "complete": True,
    }


def point_decision(scores, tolerance=1e-9):
    """Keep deterministic ranking metrics separate from strict first-place decisions."""
    if (
        not scores
        or not all(map(isfinite, scores.values()))
        or not isfinite(tolerance)
        or tolerance < 0
    ):
        raise ValueError("Expected finite scores and nonnegative finite tolerance")
    order = sorted(scores, key=lambda s: (-scores[s], s))
    contenders = [s for s in order if scores[order[0]] - scores[s] <= tolerance]
    return _decision(contenders) | {"ranking": order, "scores": scores}


def _history_controls(result, tolerance):
    if result["status"] in {"conflict", "computation_incomplete"}:
        abstain = {k: result[k] for k in ("status", "complete", "stable_first")}
        return {"one_history": abstain, "independent_ranges": abstain}
    bounds = result["score_ranges"]
    possible = [
        s
        for s, (_, high) in bounds.items()
        if not any(t != s and low - high > tolerance for t, (low, _) in bounds.items())
    ]
    return {
        "one_history": point_decision(result["baselines"]["first_feasible_scores"], tolerance),
        "independent_ranges": _decision(possible),
    }


def compare_histories(problem: Problem, features, witnesses, *, tolerance=1e-9, **budget):
    """Run fixed and learned histories under the same per-search limits."""
    if set(problem.services) != set(features):
        raise ValueError("Comparator candidates differ")
    fixed = error_scores(features)
    joint = infer(problem, tolerance=tolerance, **budget)
    alternate = replace(
        problem,
        base=fixed,
        sources={
            **{
                k: v
                for k, v in problem.sources.items()
                if k not in {"learned_base", "observed_base"}
            },
            "observed_base": "Mean log and span error rate, unavailable rates counted as zero",
        },
    )
    # A successful reviewed operation reduces suspicion in this simple control.
    # Missing success by itself contributes nothing.
    successes = {
        w.scope.service
        for w in witnesses
        if w.verified is True
        and w.scope.incident == problem.scope
        and w.event == "operation_succeeded"
        and w.source in problem.sources
        and w.semantic_reference in problem.sources
    }
    rule = {s: -float(s in successes) for s in problem.services}
    return joint, {
        "observed_only": point_decision(problem.base, tolerance),
        "error_rate": point_decision(fixed, tolerance),
        "verified_success": point_decision(rule, tolerance),
        "fixed_history": infer(alternate, tolerance=tolerance, **budget),
        **_history_controls(joint, tolerance),
    }
