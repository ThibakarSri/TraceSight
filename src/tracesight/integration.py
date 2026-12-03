"""Development bridge for a frozen observed scorer and an explicit history problem.

This is deliberately not a raw telemetry -> execution model adapter. The caller
must supply an independently reviewed history model and candidate universe.
"""
from dataclasses import replace
import math
from .model import Problem, Term
from .inference import infer


def with_learned_scores(problem: Problem, base: dict[str,float], *, scorer_reference: str,
                        history_weight: float, weight_reference: str) -> Problem:
    """Replace only base scores and scale declared history terms by frozen lambda.

    No labels or ground truth are accepted. A probability score is not a
    calibrated incident-level posterior; weight tuning must use development only.
    """
    problem.validate()
    if not scorer_reference.strip() or not weight_reference.strip():
        raise ValueError('Scorer and history-weight provenance required')
    if set(base) != set(problem.services) or any(not math.isfinite(v) or not 0 <= v <= 1 for v in base.values()):
        raise ValueError('Need finite LR scores in [0,1] for every exact candidate')
    if not math.isfinite(history_weight) or history_weight < 0:
        raise ValueError('Nonnegative finite history weight required')
    if {'learned_base','history_weight'} & set(problem.sources):
        raise ValueError('Reserved provenance key collision')
    new=replace(problem,base=dict(base),
        terms=tuple(Term(t.service,t.when,t.value*history_weight,(*t.sources,'history_weight')) for t in problem.terms),
        sources={**problem.sources,'learned_base':scorer_reference,'history_weight':weight_reference})
    new.validate()
    return new


def score_and_infer(problem, base, *, scorer_reference, history_weight, weight_reference, **budget):
    """Use the same reference inference engine; do not assert real semantic validity."""
    p=with_learned_scores(problem,base,scorer_reference=scorer_reference,history_weight=history_weight,weight_reference=weight_reference)
    return infer(p,**budget)
