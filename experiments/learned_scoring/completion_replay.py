"""Run the completion intervention on frozen OTel development folds only."""

import argparse
import json
import re
from pathlib import Path

from tracesight.completion_study import evaluate_pairs, predict_pair
from tracesight.history import AttemptSpec
from tracesight.resolve import Review
from tracesight.telemetry import load_case
from tracesight.witnesses import Scope

from .compare_observed import pilot_groups
from .masking_study import fold_models


def screen(ledger, raw, private, approvals, weight):
    models = fold_models(private)
    pairs, groups = {}, {}
    for group, system in pilot_groups(ledger).items():
        if system != "otel-demo":
            continue
        if not re.fullmatch(r"[A-Za-z0-9_-]+", group):
            raise ValueError("Invalid group")
        directory = raw / "cases" / group
        normal = load_case(directory, system, window="normal")
        case = load_case(directory, system, topology=normal.candidates)
        key = case.incident
        if list(normal.hashes + case.hashes) != private["input_hashes"][key]:
            raise ValueError("Changed telemetry")
        evidence = approvals.get(key, {"reviews": [], "attempts": []})
        attempts = [
            AttemptSpec(
                Scope(**a["scope"]), a["identity_reference"], a["stage_order_reference"]
            )
            for a in evidence["attempts"]
        ]
        pairs[key] = predict_pair(
            case,
            [Review(**r) for r in evidence["reviews"]],
            attempts,
            models[key],
            normal=normal,
            weight=weight,
            reference="development completion intervention",
        )
        groups[key] = group
    if set(models) != set(pairs) or set(approvals) - set(pairs):
        raise ValueError("Unexpected development membership")
    return pairs, groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ledger", "raw", "labels", "folds", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reviews", type=Path)
    parser.add_argument("--weight", type=float, required=True)
    args = parser.parse_args()
    approvals = json.loads(args.reviews.read_text()) if args.reviews else {}
    pairs, groups = screen(
        json.loads(args.ledger.read_text()),
        args.raw,
        json.loads(args.folds.read_text()),
        approvals,
        args.weight,
    )
    labels = {}
    for key, group in groups.items():
        labels[key] = []
        if "excluded" not in pairs[key]:
            label = json.loads(
                (args.labels / "cases" / group / "label.json").read_text()
            )
            if (label["case"], label["system"]) != (group, "otel-demo"):
                raise ValueError("Label mismatch")
            labels[key] = [
                r["service"] for r in label["faults"] if r["role"] == "required"
            ]
    result = evaluate_pairs(pairs, labels) | {"weight": args.weight}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
