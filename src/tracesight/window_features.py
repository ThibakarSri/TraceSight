"""Paired-window observations. Client calls supply soft evidence only."""

from collections import defaultdict
from math import log1p

from .features import FEATURES, extract, percentile, rate
from .telemetry import Case

RATES = ("log_error_rate", "span_error_rate", "http_5xx_rate", "join_fraction")
DURATIONS = ("duration_median", "duration_p95")
WINDOW_FEATURES = (
    *FEATURES,
    "log_share_change",
    "span_share_change",
    *(f"{name}_change" for name in (*RATES, *DURATIONS)),
    "caller_count",
    "caller_error_rate",
    "caller_error_change",
    "caller_p95_change",
)


def _routes(normal: Case):
    """Keep only caller-operation pairs with one observed downstream service."""
    by_id = defaultdict(list)
    for span in normal.spans:
        if span.key:
            by_id[span.trace, span.span].append(span)
    targets = defaultdict(set)
    for child in normal.spans:
        if not child.parent or not child.key or child.kind.casefold() != "server":
            continue
        parents = by_id[child.trace, child.parent]
        if len(parents) != 1 or len(by_id[child.trace, child.span]) != 1:
            continue
        parent = parents[0]
        if (
            parent.kind.casefold() == "client"
            and parent.value
            and len(parent.copies) == len(child.copies) == 1
        ):
            targets[parent.service, parent.value].add(child.service)
    return {key: next(iter(values)) for key, values in targets.items() if len(values) == 1}


def _call_stats(case, routes):
    calls = defaultdict(list)
    for span in case.spans:
        target = routes.get((span.service, span.value))
        if (
            target
            and span.kind.casefold() == "client"
            and span.key
            and span.key not in case.conflicts
            and len(span.copies) == 1
        ):
            calls[target].append(span)
    return {
        service: (
            len(rows),
            rate(
                [
                    s.status.casefold() == "error"
                    for s in rows
                    if isinstance(s.status, str) and s.status.strip()
                ]
            ),
            percentile([s.duration for s in rows if s.duration is not None], 0.95),
        )
        for service, rows in calls.items()
    }


def _change(current, normal, *, duration=False):
    if current is None or normal is None:
        return None
    return log1p(current) - log1p(normal) if duration else current - normal


def paired_features(case: Case, normal: Case):
    """Use each window's traffic shares to handle unequal observation volumes."""
    if (case.incident, case.system) != (normal.incident, normal.system):
        raise ValueError("Windows must belong to the same incident and system")
    if not set(normal.candidates) <= set(case.candidates):
        raise ValueError("Freeze the union of both candidate inventories first")
    current, baseline = extract(case), extract(normal)
    routes = _routes(normal)
    calls, prior = _call_stats(case, routes), _call_stats(normal, routes)
    for service, row in current.items():
        before = baseline.get(service, {})
        for kind in ("log", "span"):
            n, m = len(getattr(case, kind + "s")), len(getattr(normal, kind + "s"))
            key = kind + "_count"
            row[kind + "_share_change"] = row[key] / n - before.get(key, 0) / m if n and m else None
        for name in (*RATES, *DURATIONS):
            row[name + "_change"] = _change(row[name], before.get(name), duration=name in DURATIONS)
        count, error, latency = calls.get(service, (0, None, None))
        _, prior_error, prior_latency = prior.get(service, (0, None, None))
        row.update(
            caller_count=count,
            caller_error_rate=error,
            caller_error_change=_change(error, prior_error),
            caller_p95_change=_change(latency, prior_latency, duration=True),
        )
    return current
