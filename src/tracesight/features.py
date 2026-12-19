"""Candidate-aligned observed features; unknown denominators remain missing."""
from statistics import median
from collections import defaultdict
import math

FEATURES = ('log_count', 'log_error_rate', 'span_count', 'span_error_rate',
            'http_5xx_rate', 'duration_median', 'duration_p95', 'join_fraction')


def rate(values):
    return sum(values) / len(values) if values else None


def percentile(values, q):
    if not values:
        return None
    x = sorted(values)
    pos = (len(x) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return x[lo] + (x[hi] - x[lo]) * (pos - lo)


def extract(case):
    """One row per frozen candidate; counts are observed counts, not failure facts."""
    logs, spans = defaultdict(list), defaultdict(list)
    for row in case.logs:
        logs[row.service].append(row)
    for row in case.spans:
        spans[row.service].append(row)
    valid_spans = {r.key for r in case.spans if r.key and r.key not in case.conflicts and len(r.copies) == 1}
    result = {}
    for service in case.candidates:
        l, s = logs[service], spans[service]
        lv = [r.level.casefold() for r in l if isinstance(r.level, str) and r.level.strip()]
        sv = [r.status.casefold() for r in s if isinstance(r.status, str) and r.status.strip()]
        http = [r.http_status for r in s if r.http_status is not None]
        duration = [r.duration for r in s if r.duration is not None]
        keys = [r.key for r in l if r.key]
        result[service] = dict(zip(FEATURES, (len(l), rate(['error' in v or 'fatal' in v for v in lv]),
            len(s), rate([v == 'error' for v in sv]), rate([v >= 500 for v in http]),
            median(duration) if duration else None, percentile(duration, .95),
            rate([k in valid_spans for k in keys]))))
    return result
