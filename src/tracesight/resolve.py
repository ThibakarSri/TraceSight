"""Resolve scoped observations using independent, privately reviewed evidence."""
from dataclasses import dataclass

from .telemetry import Case, Record
from .witnesses import Scope, Witness, valid_identifier


@dataclass(frozen=True)
class Review:
    # External human review is the trust boundary. Never derive this from text.
    system: str
    incident: str
    log_source: str
    span_source: str
    service: str
    operation: str
    message: str
    attempt: str
    attempt_reference: str
    deployment_revision: str
    source_revision: str
    emission_site: str
    reviewer: str
    event: str
    approved: bool = False


@dataclass(frozen=True)
class Resolution:
    log: Record
    span: Record | None
    reason: str
    witness: Witness | None = None


def resolve(case: Case, reviews=()):
    """Resolve each log once. Ambiguous context or review keeps the fact unknown."""
    spans = {s.key: s for s in case.spans if s.key}
    by_source = {}
    for item in reviews:
        if item.approved is True and (item.system, item.incident) == (case.system, case.incident):
            by_source.setdefault(item.log_source, []).append(item)
    for log in case.logs:
        span = spans.get(log.key)
        if not span:
            yield Resolution(log, None, "missing_context" if log.key else "invalid_context")
            continue
        if log.key in case.conflicts or len(span.copies) != 1:
            yield Resolution(log, None, "ambiguous_context")
            continue
        if not span.value or not log.value:
            yield Resolution(log, span, "missing_operation_or_message")
            continue
        matches = by_source.get(log.source, [])
        if len(matches) != 1:
            yield Resolution(log, span, "ambiguous_review" if matches else "unreviewed")
            continue
        rule = matches[0]
        expected = (span.source, log.service, span.value, log.value)
        if ((rule.span_source, rule.service, rule.operation, rule.message) != expected
                or rule.source_revision != rule.deployment_revision
                or not all(valid_identifier(v) for k, v in vars(rule).items() if k != "approved")
                or rule.event not in {"handler_started", "operation_succeeded"}
                or (case.system == "otel-demo" and log.service == "payment"
                    and (log.value.strip() == "Transaction complete."
                         or (log.value.strip() == "Charge request received."
                             and rule.event != "handler_started")))):
            yield Resolution(log, span, "unsupported_review")
            continue
        scope = Scope(case.incident, log.service, log.trace, log.span, span.value, rule.attempt)
        reference = " | ".join((rule.source_revision, rule.emission_site, rule.span_source,
                                rule.attempt_reference, rule.reviewer))
        yield Resolution(log, span, "reviewed", Witness(scope, rule.event, log.source, reference, True))
