"""Compare paired scoring within and across systems on the development pilot."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from tracesight.adapters import file_hash
from tracesight.window_features import WINDOW_FEATURES

from .compare_observed import Incident, compare
from .cross_system import system_report
from .pilot_data import FILES, REVISION, pilot_groups


def assemble(ledger, raw, prepared, labels):
    systems, hashes, cases = {}, {}, []
    totals = defaultdict(Counter)
    for group, system in sorted(pilot_groups(ledger).items()):
        key = sha256(group.encode()).hexdigest()
        data = json.loads((prepared / f"{key}_PRIVATE.json").read_text())
        actual = [file_hash(raw / "cases" / group / f) for f in FILES]
        if (data["incident"], data["system"], data["hashes"]) != (key, system, actual):
            raise ValueError("Incident identity or input digest mismatch")
        rows = data["rows"]
        if not rows or any(set(row) != set(WINDOW_FEATURES) for row in rows.values()):
            raise ValueError("Expected paired-window features for each candidate")
        label = json.loads((labels / "cases" / group / "label.json").read_text())
        if (label["case"], label["system"]) != (group, system):
            raise ValueError("Mismatched evaluation label")
        required = frozenset(
            r["service"] for r in label["faults"] if r["role"] == "required"
        )
        if not required or not all(isinstance(s, str) and s.strip() for s in required):
            raise ValueError("Missing required service labels")
        cases.append(Incident(key, rows, required))
        hashes[key], systems[key] = actual, system
        totals[system].update(data["counts"])
        totals[system].update(
            incidents=1,
            any_root=int(bool(required & rows.keys())),
            all_roots=int(required <= rows.keys()),
            required_services=len(required),
            retrieved=len(required & rows.keys()),
        )
    return cases, systems, hashes, totals


def export_tables(output, cases, systems):
    """Keep answers in a separate file. Identifier columns are never model inputs."""
    with (output / "features_PRIVATE.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["incident", "system", "service", *WINDOW_FEATURES])
        for case in cases:
            for service, row in case.rows.items():
                writer.writerow(
                    [
                        case.key,
                        systems[case.key],
                        service,
                        *(row[name] for name in WINDOW_FEATURES),
                    ]
                )
    with (output / "roots_PRIVATE.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["incident", "required_service"])
        for case in cases:
            writer.writerows((case.key, name) for name in sorted(case.positives))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ledger", "raw", "prepared", "labels", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    ledger = json.loads(args.ledger.read_text())
    cases, systems, hashes, totals = assemble(
        ledger, args.raw, args.prepared, args.labels
    )
    summary, private = compare(cases, paired=True, folds=5)
    private.update(input_hashes=hashes, cohort="pilot")
    report = dict(
        revision=REVISION,
        counts=totals,
        five_fold=summary,
        transfer=system_report(cases, systems, paired=True),
    )
    args.output.mkdir(parents=True, exist_ok=True)
    export_tables(args.output, cases, systems)
    for name, data in (("paired_PRIVATE.json", private), ("aggregate.json", report)):
        (args.output / name).write_text(
            json.dumps(data, allow_nan=False, indent=2) + "\n"
        )


if __name__ == "__main__":
    main()
