"""Pinned ops-lite pilot acquisition. Keep evaluator files outside telemetry."""

import argparse
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

REVISION = "581eba39d0bfd2d397eded6cd7cbe3303255521a"
FILES = tuple(
    f"{window}_{kind}.parquet"
    for window in ("normal", "abnormal")
    for kind in ("logs", "traces")
)


def pilot_groups(ledger):
    groups = {}
    seen = set()
    for row in ledger["groups"]:
        key = row["group"]
        if key in seen or not re.fullmatch(r"[A-Za-z0-9_-]+", key):
            raise ValueError("Duplicate or invalid incident identifier")
        seen.add(key)
        if row["pilot"] is True:
            if row["partition"] != "development":
                raise ValueError("Pilot incident outside development partition")
            groups[key] = row["system"]
    return groups


def validate_file(path, group, system, filename):
    if filename == "label.json":
        data = json.loads(path.read_bytes())
        if (data["case"], data["system"]) != (group, system):
            raise ValueError("Evaluator identity mismatch")
    else:
        import pyarrow.parquet as pq

        pq.read_metadata(path)


def fetch(job):
    root, group, system, filename = job
    path = root / "cases" / group / filename
    if path.exists():
        validate_file(path, group, system, filename)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://huggingface.co/datasets/anon-ops/ops-lite/resolve/{REVISION}/cases/{group}/{filename}"
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        tmp = Path(handle.name)
    try:
        subprocess.run(
            [
                "curl",
                "--fail",
                "--silent",
                "--show-error",
                "--location",
                "--proto",
                "=https",
                "--retry",
                "2",
                "--max-time",
                "120",
                "--output",
                str(tmp),
                url,
            ],
            check=True,
        )
        validate_file(tmp, group, system, filename)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("raw", type=Path)
    parser.add_argument("labels", type=Path)
    args = parser.parse_args()
    raw, labels = args.raw.resolve(), args.labels.resolve()
    if raw.is_relative_to(labels) or labels.is_relative_to(raw):
        parser.error("Provide separate telemetry and evaluator directories")
    groups = pilot_groups(json.loads(args.ledger.read_text()))
    jobs = [
        (labels if name == "label.json" else raw, key, system, name)
        for key, system in groups.items()
        for name in (*FILES, "label.json")
    ]
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(fetch, jobs))
    print(f"Validated {len(jobs)} files for {len(groups)} development incidents")


def replay_groups(ledger, private):
    """Permit the original OTel cohort or the entire development cohort."""
    groups = pilot_groups(ledger)
    if private.get("cohort", "otel-demo") == "otel-demo":
        groups = {g: s for g, s in groups.items() if s == "otel-demo"}
    elif private["cohort"] != "pilot":
        raise ValueError("Unexpected cohort")
    expected = {sha256(g.encode()).hexdigest() for g in groups}
    if (
        not expected
        or set(private["input_hashes"]) != expected
        or set(private["evidence"]) != expected
    ):
        raise ValueError("Incomplete or out-of-scope replay manifest")
    return groups


if __name__ == "__main__":
    main()
