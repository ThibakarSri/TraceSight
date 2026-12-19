"""Scope-safe witness handling. Real log semantics require independent review."""

from dataclasses import dataclass
from .model import Constraint


@dataclass(frozen=True)
class Scope:
    incident: str
    service: str
    trace_id: str
    span_id: str
    operation: str
    attempt: str


@dataclass(frozen=True)
class Witness:
    scope: Scope
    event: str
    source: str
    semantic_reference: str
    verified: bool


def valid_identifier(value: object) -> bool:
    """Reject placeholders. Dataset adapters additionally validate ID formats."""
    return (isinstance(value, str) and bool(value) and value == value.strip()
            and value.isprintable() and value.casefold() not in
            {"unknown", "none", "null", "nan", "n/a", "<na>", "-"}
            and set(value) != {"0"})


def constraints_for(scope: Scope, variable_prefix: str,
                    witnesses: list[Witness]) -> list[Constraint]:
    """Compile only exact-scope, verified stage witnesses.

    Completion refers to the named operation, not service-wide health.
    Missing records and generic log emission deliberately add no hard rule.
    """
    if not valid_identifier(variable_prefix) or not all(
        valid_identifier(value) for value in vars(scope).values()
    ):
        return []
    mapping = {"handler_started": "entered", "operation_succeeded": "completed"}
    output = []
    for index, witness in enumerate(witnesses):
        if (witness.scope != scope or witness.verified is not True
                or not valid_identifier(witness.source)
                or not valid_identifier(witness.semantic_reference)):
            continue
        if witness.event not in mapping:
            continue
        output.append(Constraint(
            f"witness_{index}_{witness.event}",
            (f"{variable_prefix}.{mapping[witness.event]}",), (("yes",),),
            (witness.source, witness.semantic_reference),
        ))
    return output
