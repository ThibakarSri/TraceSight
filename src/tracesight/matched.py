"""Evaluate joint decisions against equally selective point-score controls."""

from math import isfinite

from .decision_evaluation import evaluate_decisions


def _match(records, target):
    """Keep the largest first-to-second score gaps. Never split a boundary tie."""
    ranked = []
    for record in records:
        decision = record["output"]
        if decision["status"] != "stable":
            continue
        scores = decision["scores"]
        if set(scores) != set(record["candidates"]) or not all(
            map(isfinite, scores.values())
        ):
            raise ValueError("Incomplete or invalid control scores")
        (winner,) = decision["stable_first"]
        competitors = [v for k, v in scores.items() if k != winner]
        gap = scores[winner] - max(competitors) if competitors else float("inf")
        if gap <= 0:
            raise ValueError("A firm control needs a unique highest score")
        ranked.append((gap, record))
    if not target or len(ranked) < target:
        return {"status": "inconclusive", "reason": "no_common_positive_coverage"}
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    if len(ranked) > target and ranked[target - 1][0] == ranked[target][0]:
        return {"status": "inconclusive", "reason": "boundary_tie"}
    wrong = sum(
        row["output"]["stable_first"][0] not in row["roots"]
        for _, row in ranked[:target]
    )
    return {
        "status": "matched",
        "decisions": target,
        "wrong": wrong,
        "risk": wrong / target,
    }


def matched_report(predictions, labels):
    """One fixed intervention and weight per cohort. Accept only screened cases."""
    if not predictions or predictions.keys() != labels.keys():
        raise ValueError("Predictions and required labels must cover the same cohort")
    methods = {"joint": [], "one_history": [], "observed_only": []}
    for key, report in predictions.items():
        roots = labels[key]
        candidates = report["candidates"]
        if (
            report.get("scope") != key
            or len(set(candidates)) != len(candidates)
            or not isinstance(roots, (list, tuple, set, frozenset))
            or not all(isinstance(s, str) and s.strip() for s in roots)
        ):
            raise ValueError("Invalid scope, candidate list or required labels")
        for method, rows in methods.items():
            decision = report if method == "joint" else report["controls"][method]
            rows.append(
                dict(incident=key, roots=roots, candidates=candidates, output=decision)
            )
    metrics = {name: evaluate_decisions(rows) for name, rows in methods.items()}
    joint = metrics["joint"]
    comparisons = {}
    for name in ("one_history", "observed_only"):
        result = _match(methods[name], joint["stable_decisions"])
        if result["status"] == "matched":
            result["joint_minus_control_risk"] = (
                joint["firm_error_any_required"] - result["risk"]
            )
        comparisons[name] = result
    return {"unfiltered": metrics, "at_joint_coverage": comparisons}
