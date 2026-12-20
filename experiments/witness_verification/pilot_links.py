"""Recover concrete log, server span and caller span references for human review."""

import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

import pandas as pd

from experiments.learned_scoring.pilot_data import pilot_groups
from tracesight.adapters import file_hash


def unique_spans(frame):
    """Reject repeated trace/span IDs even when their service names differ."""
    trace = frame["trace_id"].str.lower()
    span = frame["span_id"].str.lower()
    valid = (
        trace.str.fullmatch("[0-9a-f]{32}", na=False)
        & span.str.fullmatch("[0-9a-f]{16}", na=False)
        & trace.ne("0" * 32)
        & span.ne("0" * 16)
    )
    keys = pd.MultiIndex.from_arrays([trace, span])
    return {keys[i]: i for i in frame.index[valid & ~keys.duplicated(keep=False)]}


def linked_calls(frame, samples):
    """Return physical client references for sampled, uniquely linked server logs."""
    frame = frame.reset_index(drop=True)
    index = unique_spans(frame)
    links = []
    for sample in samples:
        position = int(sample["span_source"].split("#row=")[1])
        server = frame.iloc[position]
        if str(server["attr.span_kind"]).lower() != "server":
            continue
        trace = str(server["trace_id"]).lower()
        if index.get((trace, str(server["span_id"]).lower())) != position:
            continue
        parent = index.get((trace, str(server["parent_span_id"]).lower()))
        if parent is None:
            continue
        caller = frame.iloc[parent]
        if str(caller["attr.span_kind"]).lower() != "client":
            continue
        if (
            not isinstance(caller["service_name"], str)
            or not caller["service_name"].strip()
        ):
            continue
        links.append({**sample, "client_row": parent, "caller": caller["service_name"]})
    return links


def audit(ledger, raw, prepared, output):
    totals = Counter()
    output.mkdir(parents=True, exist_ok=True)
    for group, system in pilot_groups(ledger).items():
        key = sha256(group.encode()).hexdigest()
        packet = json.loads((prepared / f"{key}_PRIVATE.json").read_text())
        directory = raw / "cases" / group
        logs, spans = (
            directory / f"abnormal_{kind}.parquet" for kind in ("logs", "traces")
        )
        if (packet["incident"], packet["system"], packet["hashes"][2:]) != (
            key,
            system,
            [file_hash(logs), file_hash(spans)],
        ):
            raise ValueError("Review packet identity mismatch")
        samples = packet["review_samples"]
        links = []
        if samples:
            columns = [
                "trace_id",
                "span_id",
                "parent_span_id",
                "service_name",
                "attr.span_kind",
            ]
            links = linked_calls(pd.read_parquet(spans, columns=columns), samples)
        totals.update(
            incidents=1,
            samples=len(samples),
            linked_samples=len(links),
            linked_incidents=int(bool(links)),
        )
        evidence = dict(
            incident=key, system=system, links=links, status="requires_review"
        )
        (output / f"{key}_PRIVATE.json").write_text(
            json.dumps(evidence, allow_nan=False)
        )
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ledger", "raw", "prepared", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    totals = audit(
        json.loads(args.ledger.read_text()), args.raw, args.prepared, args.output
    )
    print(json.dumps(totals, indent=2))


if __name__ == "__main__":
    main()
