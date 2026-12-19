import json
from pathlib import Path

import pytest

from tracesight.comparators import compare_histories, point_decision
from tracesight.model import from_dict


def example(name):
    path = Path(__file__).parents[1] / "examples" / f"{name}.json"
    problem = from_dict(json.loads(path.read_text()))
    features = {s: {"log_error_rate": None, "span_error_rate": 0} for s in problem.services}
    return problem, features


def test_strict_ties_allow_order_but_no_firm_choice():
    result = point_decision({"b": 0.5, "a": 0.5})
    assert result["ranking"] == ["a", "b"]
    assert not result["stable_first"]


def test_independent_bounds_lose_shared_uncertainty():
    problem, features = example("joint_stable")
    joint, controls = compare_histories(problem, features, [])
    assert joint["status"] == "stable"
    assert controls["independent_ranges"]["status"] == "ambiguous"
    assert controls["one_history"]["stable_first"] == joint["stable_first"]
    assert controls["verified_success"]["status"] == "ambiguous"
    assert controls["fixed_history"]["status"] == "ambiguous"
    with pytest.raises(ValueError, match="candidates"):
        compare_histories(problem, {}, [])


@pytest.mark.parametrize(
    "name,limit,status",
    [("conflict", 100, "conflict"), ("joint_stable", 1, "computation_incomplete")],
)
def test_history_controls_respect_abstentions(name, limit, status):
    problem, features = example(name)
    joint, controls = compare_histories(problem, features, [], max_assignments=limit)
    assert joint["status"] == status
    for method in ("fixed_history", "one_history", "independent_ranges"):
        assert controls[method]["status"] == status
        assert controls[method]["stable_first"] == []
