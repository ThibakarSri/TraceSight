"""Compile independently reviewed attempt scopes into a bounded history model.

A scope specification is a human attestation, not a guess from missing spans.
No default score penalty is assigned to an unknown completion.
"""

import json
from dataclasses import dataclass
from hashlib import sha256

from .model import Constraint, Problem, Term, Variable
from .resolve import resolve
from .witnesses import Scope, constraints_for, valid_identifier


class SemanticGateBlocked(ValueError):
    """The case has no independently supported execution model."""


@dataclass(frozen=True)
class AttemptSpec:
    scope: Scope
    identity_reference: str
    stage_order_reference: str


def prefix(scope: Scope) -> str:
    return "attempt_" + sha256(json.dumps(vars(scope), sort_keys=True).encode()).hexdigest()


def compile_case(case, reviews, attempts, base, *, base_reference, terms=(), term_sources=None):
    """Build a label-free model from surviving observations and frozen scope specs.

    Specs must be independently attested before masking. Reviewed log evidence
    may disappear; the independently established scope and order remain fixed.
    Terms are explicit, predeclared modelling assumptions, not inferred failures.
    """
    attempts = tuple(attempts)
    if not attempts:
        raise SemanticGateBlocked("No independently reviewed attempt scope")
    if not valid_identifier(base_reference):
        raise ValueError("Base-score provenance required")
    sources = {"observed_base": base_reference}
    variables, constraints = [], []
    seen = set()
    witnesses = [r.witness for r in resolve(case, reviews) if r.witness is not None]
    for spec in attempts:
        scope = spec.scope
        if (
            scope.incident != case.incident
            or scope.service not in case.candidates
            or not all(valid_identifier(v) for v in vars(scope).values())
            or not valid_identifier(spec.identity_reference)
            or not valid_identifier(spec.stage_order_reference)
            or scope in seen
        ):
            raise ValueError("Invalid or duplicate independently reviewed attempt")
        seen.add(scope)
        p = prefix(scope)
        identity, order = p + ".identity", p + ".order"
        sources[identity] = spec.identity_reference
        sources[order] = spec.stage_order_reference
        entered, completed = p + ".entered", p + ".completed"
        variables.extend((Variable(entered, ("no", "yes")), Variable(completed, ("no", "yes"))))
        constraints.append(
            Constraint(
                p + ".stage_order",
                (entered, completed),
                (("no", "no"), ("yes", "no"), ("yes", "yes")),
                (identity, order),
            )
        )
        matching = [w for w in witnesses if w.scope == scope]
        for w in matching:
            sources[w.source] = "Reviewed surviving event: " + w.event
            sources[w.semantic_reference] = w.semantic_reference
        for c in constraints_for(scope, p, matching):
            constraints.append(Constraint(p + "." + c.name, c.variables, c.allowed, c.sources))
    for key, value in (term_sources or {}).items():
        if key in sources or not valid_identifier(key) or not valid_identifier(value):
            raise ValueError("Invalid or conflicting score provenance")
        sources[key] = value
    problem = Problem(
        case.candidates,
        tuple(variables),
        tuple(constraints),
        dict(base),
        tuple(terms),
        sources,
        case.incident,
    )
    problem.validate()
    return problem


def progress_terms(attempts: tuple[AttemptSpec, ...]) -> tuple[tuple[Term, ...], dict[str, str]]:
    """Average hypothetical unfinished work over distinct attempts per service."""
    from collections import Counter

    scopes = [spec.scope for spec in attempts]
    if not scopes or len(scopes) != len(set(scopes)):
        raise ValueError("Expected distinct reviewed attempts")
    counts = Counter(scope.service for scope in scopes)
    rule = "progress_fraction_v1"
    terms = []
    for scope in sorted(scopes, key=prefix):
        key = prefix(scope)
        terms.append(
            Term(
                scope.service,
                ((key + ".entered", "yes"), (key + ".completed", "no")),
                1.0 / counts[scope.service],
                (rule, key + ".identity", key + ".order"),
            )
        )
    return tuple(terms), {
        rule: "Fraction of modelled attempts entered but unfinished in this history"
    }
