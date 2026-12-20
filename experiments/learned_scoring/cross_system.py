"""Leave one entire system out of each development fit."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from tracesight.ranking import summarize_ranks

from .compare_observed import compare, load_archive, pilot_groups


def system_report(cases, systems, *, paired=False):
    keys = [case.key for case in cases]
    if set(keys) != set(systems) or not all(systems.values()):
        raise ValueError("Expected system membership for exactly the scored incidents")
    groups = [systems[key] for key in keys]
    names = sorted(set(groups))
    if len(names) < 2:
        raise ValueError("Need at least two systems")
    summary, private = compare(cases, paired=paired, folds=len(names), groups=groups)
    per_system = {}
    for fold in private["folds"]:
        held = {systems[key] for key in fold["validation"]}
        trained = {systems[key] for key in fold["train"]}
        if len(held) != 1 or held & trained or held | trained != set(names):
            raise ValueError("Invalid system split")
        name = next(iter(held))
        per_system[name] = {
            method: summarize_ranks(
                private["evidence"][key][method]["rank"] for key in fold["validation"]
            )
            for method in summary["metrics"]
        }
    return {"pooled": summary, "by_system": per_system}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ledger", "archive", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    ledger = json.loads(args.ledger.read_text())
    cases, excluded = load_archive(ledger, args.archive)
    systems = {
        sha256(key.encode()).hexdigest(): system
        for key, system in pilot_groups(ledger).items()
    }
    report = system_report(cases, systems)
    report.update(excluded_blank_rows=excluded, archive_sha256=ledger["pilot_sha256"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    main()
