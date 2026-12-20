"""Extract candidate features and review references without opening labels."""

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from tracesight.resolve import resolve
from tracesight.telemetry import load_case
from tracesight.window_features import paired_features

from .pilot_data import pilot_groups


def review_index(case):
    """Retain one concrete context per service/operation plus its frequency."""
    reasons = Counter()
    samples = {}
    for match in resolve(case):
        reasons[match.reason] += 1
        if match.reason != "unreviewed":
            continue
        log, span = match.log, match.span
        key = (log.service, span.value)
        item = samples.setdefault(
            key,
            dict(
                service=log.service,
                operation=span.value,
                log_source=log.source,
                span_source=span.source,
                occurrences=0,
            ),
        )
        item["occurrences"] += 1
    return dict(reasons), list(samples.values())


def prepare(job):
    path, system, output = job
    normal = load_case(path, system, window="normal")
    case = load_case(path, system, topology=normal.candidates)
    rows = paired_features(case, normal)
    if not rows:
        raise ValueError("No candidate service in either window")
    reasons, samples = review_index(case)
    counts = dict(
        normal_logs=len(normal.logs),
        normal_spans=len(normal.spans),
        abnormal_logs=len(case.logs),
        abnormal_spans=len(case.spans),
        candidates=len(rows),
        rejected=len(normal.rejected) + len(case.rejected),
        reviewable_logs=reasons.get("unreviewed", 0),
        reviewable_incidents=int(bool(samples)),
        caller_rows=sum(row["caller_count"] > 0 for row in rows.values()),
    )
    bundle = dict(
        system=system,
        incident=case.incident,
        hashes=normal.hashes + case.hashes,
        rows=rows,
        counts=counts,
        resolution=reasons,
        review_samples=samples,
    )
    target = output / f"{case.incident}_PRIVATE.json"
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(bundle, allow_nan=False))
    temp.replace(target)
    return system, counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("raw", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    groups = pilot_groups(json.loads(args.ledger.read_text()))
    args.output.mkdir(parents=True, exist_ok=True)
    totals = {}
    jobs = [
        (args.raw / "cases" / group, system, args.output)
        for group, system in groups.items()
    ]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for system, counts in pool.map(prepare, jobs):
            total = totals.setdefault(system, Counter())
            total.update(counts)
            total["incidents"] += 1
    print(json.dumps(totals, indent=2))


if __name__ == "__main__":
    main()
