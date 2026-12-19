"""Small independent exhaustive oracle for joint history comparisons."""

from fractions import Fraction
from itertools import product
from random import Random

import pytest

from tracesight.inference import infer
from tracesight.model import Constraint, Problem, Term, Variable


def generate(seed: int) -> Problem:
    rng = Random(seed)
    services = ("a", "b", "c")
    variables = tuple(Variable(str(i), ("0", "1")) for i in range(4))
    rules = []
    for i in range(3):
        allowed = tuple(row for row in product("01", repeat=2) if rng.random() < 0.65)
        rules.append(Constraint(f"edge{i}", (str(i), str(i + 1)), allowed, ("fixture",)))
    terms = tuple(
        Term(
            rng.choice(services),
            ((v.name, rng.choice(v.domain)),),
            rng.randrange(-4, 5) / 4,
            ("fixture",),
        )
        for v in variables
        for _ in range(2)
    )
    return Problem(
        services,
        variables,
        tuple(rules),
        {s: rng.randrange(3) / 4 for s in services},
        terms,
        {"fixture": "generated test only"},
        str(seed),
    )


def oracle(problem: Problem):
    # Expand partial mappings, then eliminate forbidden assignments by set membership.
    states = [{}]
    for variable in reversed(problem.variables):
        states = [state | {variable.name: value} for state in states for value in variable.domain]
    for rule in problem.constraints:
        options = [set(zip(rule.variables, row, strict=True)) for row in rule.allowed]
        states = [state for state in states if any(option <= state.items() for option in options)]
    table = []
    for state in states:
        row = {s: Fraction(v) for s, v in problem.base.items()}
        for term in problem.terms:
            if set(term.when) <= state.items():
                row[term.service] += Fraction(term.value)
        table.append(row)
    return table


@pytest.mark.parametrize("seed", range(64))
def test_joint_margins_match_exact_rational_oracle(seed):
    problem = generate(seed)
    rows = oracle(problem)
    result = infer(problem)
    assert result["compatible_states"] == len(rows)
    if not rows:
        assert result["status"] == "conflict"
        return
    margins = {
        (s, t): min(row[s] - row[t] for row in rows)
        for s in problem.services
        for t in problem.services
        if s != t
    }
    assert {(p["left"], p["right"]): p["minimum_margin"] for p in result["comparisons"]} == margins
    winners = [
        s
        for s in problem.services
        if all(row[s] > max(v for k, v in row.items() if k != s) for row in rows)
    ]
    assert result["stable_first"] == winners
    assert result["status"] == ("stable" if winners else "ambiguous")


def test_budget_exhaustion_never_returns_partial_certificate():
    result = infer(generate(11), max_assignments=15)
    assert result["status"] == "computation_incomplete"
    assert not result["stable_first"] and not result["comparisons"]
