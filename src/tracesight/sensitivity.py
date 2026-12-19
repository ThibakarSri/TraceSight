"""Exploratory history-weight sweep over a single unscaled, label-free model."""

import math

from .inference import infer
from .integration import with_learned_scores
from .model import Problem


def sweep(problem: Problem, weights, **budget):
    """Hold all observations fixed. Never select a weight from inference results."""
    grid = tuple(weights)
    if (
        not grid
        or 0 not in grid
        or len(set(grid)) != len(grid)
        or any(type(w) not in (int, float) or not math.isfinite(w) or w < 0 for w in grid)
    ):
        raise ValueError("Use distinct finite nonnegative weights including zero")
    rows = []
    for weight in grid:
        scaled = with_learned_scores(
            problem,
            problem.base,
            scorer_reference=problem.sources["observed_base"],
            history_weight=weight,
            weight_reference="development sensitivity grid",
        )
        result = infer(scaled, **budget)
        rows.append(
            {
                "weight": weight,
                "status": result["status"],
                "stable_first": result["stable_first"],
                "shortlist": result.get("undominated_candidates", []),
                "complete": result["complete"],
                "compatible_states": result["compatible_states"],
            }
        )
    return rows
