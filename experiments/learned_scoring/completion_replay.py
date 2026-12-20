"""Run the completion intervention on frozen development folds."""

import argparse
import json
from hashlib import sha256
from math import isfinite
from pathlib import Path

from tracesight.adapters import file_hash
from tracesight.completion_study import evaluate_pairs, predict_pair
from tracesight.history import AttemptSpec
from tracesight.resolve import Review
from tracesight.telemetry import load_case
from tracesight.witnesses import Scope

from .masking_study import fold_models
from .pilot_data import FILES, replay_groups


def screen(ledger, raw, private, approvals, weight):
    if not isfinite(weight) or weight < 0:
        raise ValueError("Expected a nonnegative finite weight")
    models = fold_models(private)
    pairs, groups = {}, {}
    for group, system in replay_groups(ledger, private).items():
        directory = raw / "cases" / group
        key = sha256(group.encode()).hexdigest()
        groups[key] = (group, system)
        if key not in approvals:
            if [file_hash(directory / f) for f in FILES] != private["input_hashes"][
                key
            ]:
                raise ValueError("Changed telemetry")
            pairs[key] = {"excluded": "unverified_attempt"}
            continue
        normal = load_case(directory, system, window="normal")
        case = load_case(directory, system, topology=normal.candidates)
        if list(normal.hashes + case.hashes) != private["input_hashes"][key]:
            raise ValueError("Changed telemetry")
        evidence = approvals[key]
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
    for key, (group, system) in groups.items():
        labels[key] = []
        if "excluded" not in pairs[key]:
            label = json.loads(
                (args.labels / "cases" / group / "label.json").read_text()
            )
            if (label["case"], label["system"]) != (group, system):
                raise ValueError("Label mismatch")
            labels[key] = [
                r["service"] for r in label["faults"] if r["role"] == "required"
            ]
    result = evaluate_pairs(pairs, labels) | {"weight": args.weight}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
