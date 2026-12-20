from copy import deepcopy
from dataclasses import replace

import pytest
from test_next_phase import fixture

from tracesight.comparators import point_decision
from tracesight.completion_study import evaluate_pairs, predict_pair
from tracesight.masking import record_mask
from tracesight.matched import matched_report
from tracesight.scoring import FrozenScorer


def example():
    case, attempt, reviews = fixture()
    scorer = FrozenScorer(
        (0,) * 8, (0,) * 16, (1,) * 16, (-0.3,) + (0,) * 15, 0, "fixture"
    )
    return case, attempt, reviews, scorer


def test_intervention_keeps_unknown_and_blocks_unreviewed():
    case, attempt, reviews, scorer = example()
    args = dict(weight=0.5, reference="illustrative")
    pair = predict_pair(case, reviews, [attempt], scorer, **args)
    assert pair["original"]["stable_first"] == ["gateway"]
    assert pair["masked"]["status"] == "ambiguous"
    assert pair["masked"]["compatible_states"] == 2
    assert pair["masked"]["masked_log_count"] == 1
    blocked = predict_pair(case, [], [attempt], scorer, **args)
    assert evaluate_pairs({"x": blocked}, {"x": []})["status"] == "inconclusive"
    summary = evaluate_pairs(
        {"fixture": pair, "x": blocked}, {"fixture": ["gateway"], "x": []}
    )
    assert summary["eligible"] == 1
    assert (
        summary["masked"]["at_joint_coverage"]["one_history"]["status"]
        == "inconclusive"
    )
    assert summary["original"]["at_joint_coverage"]["one_history"]["risk"] == 0
    pair["masked"]["candidates"] = ["x"]
    with pytest.raises(ValueError):
        evaluate_pairs({"fixture": pair}, {"fixture": ["gateway"]})


def test_wrong_retry_and_truncated_search():
    case, attempt, reviews, scorer = example()
    args = dict(weight=1, reference="fixture", max_assignments=1)
    other = replace(reviews[1], attempt="different")
    assert predict_pair(case, [reviews[0], other], [attempt], scorer, **args) == {
        "excluded": "no_reviewed_completion"
    }
    pair = predict_pair(case, reviews, [attempt], scorer, **args)
    report = evaluate_pairs({"fixture": pair}, {"fixture": ["gateway"]})
    assert report["masked"]["unfiltered"]["joint"]["computation_incomplete_rate"] == 1


def test_matching_uses_score_gap_and_does_not_split_ties():
    def row(key, joint, gap):
        point = point_decision({"a": gap, "b": 0})
        return dict(
            scope=key,
            candidates=["a", "b"],
            **joint,
            controls={"observed_only": point, "one_history": point},
        )

    first = row("1", point_decision({"a": 1, "b": 0}), 1)
    second = row("2", point_decision({"a": 1, "b": 1}), 2)
    labels = {"1": ["a"], "2": ["absent"]}
    result = matched_report({"1": first, "2": second}, labels)
    assert result["at_joint_coverage"]["one_history"]["joint_minus_control_risk"] == -1
    second["controls"] = deepcopy(first["controls"])
    result = matched_report({"1": first, "2": second}, labels)
    assert result["at_joint_coverage"]["observed_only"]["reason"] == "boundary_tie"
    with pytest.raises(ValueError):
        matched_report({"1": first}, labels)


def test_record_mask_is_order_independent_and_nested():
    case, *_ = example()
    rows = case.logs + case.spans
    low = record_mask(rows, "fixture", 0.5, 42)
    assert low == record_mask(reversed(rows), "fixture", 0.5, 42)
    assert set(low) <= set(record_mask(rows, "fixture", 1, 42))
    assert not record_mask(rows, "fixture", 0, 42)
    with pytest.raises(ValueError):
        record_mask(rows, "fixture", -1, 42)


def test_system_transfer_keeps_retrieval_misses():
    pytest.importorskip("sklearn")
    pytest.importorskip("pandas")
    from experiments.learned_scoring.compare_observed import Incident
    from experiments.learned_scoring.cross_system import system_report
    from tracesight.features import FEATURES

    rows = {"a": dict.fromkeys(FEATURES, 1), "b": dict.fromkeys(FEATURES, 0)}
    cases = [Incident(str(i), rows, frozenset(["a"] if i else [])) for i in range(6)]
    systems = {str(i): str(i // 2) for i in range(6)}
    report = system_report(cases, systems)
    assert report["by_system"]["0"]["base_lr_0.1"]["root_absent"] == 1
    assert report["pooled"]["metrics"]["random_forest"]["incidents"] == 6
    with pytest.raises(ValueError):
        system_report(cases, dict.fromkeys(systems, "single"))
