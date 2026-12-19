"""Replay exposed development folds under client-span removal."""

import argparse
import json
import re
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

from tracesight.comparators import error_scores, point_decision
from tracesight.decision_evaluation import evaluate_decisions
from tracesight.features import extract
from tracesight.masking import client_mask
from tracesight.pipeline import diagnose
from tracesight.ranking import ranking_metrics
from tracesight.scoring import FrozenScorer
from tracesight.telemetry import load_case

from .compare_observed import pilot_groups

VARIANTS = {
    "original": (0.0, 0),
    "half_17": (0.5, 17),
    "half_42": (0.5, 42),
    "half_73": (0.5, 73),
    "all": (1.0, 0),
}


def fold_models(private):
    models = {}
    for fold in private["folds"]:
        for key in fold["validation"]:
            if key in models or key in fold["train"]:
                raise ValueError("Repeated validation or training overlap")
            scorer = FrozenScorer.from_payload(fold["models"]["paired_lr_0.1"])
            reference = sha256(json.dumps(sorted(fold["train"])).encode()).hexdigest()
            if scorer.training_reference != reference:
                raise ValueError("Scorer does not match training manifest")
            models[key] = scorer
    if set(models) != set(private["evidence"]):
        raise ValueError("Incomplete replay manifest")
    return models


def replay(ledger, raw, private):
    models = fold_models(private)
    outputs = {}
    for group, system in pilot_groups(ledger).items():
        if system != "otel-demo":
            continue
        if not re.fullmatch(r"[A-Za-z0-9_-]+", group):
            raise ValueError("Invalid group")
        path = raw / "cases" / group
        normal = load_case(path, system, window="normal")
        case = load_case(path, system, topology=normal.candidates)
        key = case.incident
        if list(normal.hashes + case.hashes) != private["input_hashes"][key]:
            raise ValueError("Input hash mismatch")
        outputs[group] = {}
        for name, (fraction, seed) in VARIANTS.items():
            removed = client_mask(case, fraction, seed)
            result = diagnose(
                case,
                [],
                [],
                models[key],
                normal=normal,
                masked_spans=removed,
                history_weight=0,
                weight_reference="observed-only replay",
            )
            if result["status"] != "semantic_gate_blocked":
                raise ValueError("Missing reviews must block execution claims")
            scores = result["observed_scores"]
            if name == "original" and scores != private["evidence"][key]["paired_lr_0.1"]["scores"]:
                raise ValueError("Original fold predictions changed")
            hidden = set(removed)
            surviving = replace(case, spans=tuple(s for s in case.spans if s.source not in hidden))
            outputs[group][name] = {
                "removed": removed,
                "scorer": models[key].digest(),
                "candidates": case.candidates,
                "paired_lr": point_decision(scores),
                "error_rate": point_decision(error_scores(extract(surviving))),
            }
    if {sha256(g.encode()).hexdigest() for g in outputs} != set(models):
        raise ValueError("Unexpected incident coverage")
    return outputs


def evaluate(outputs, labels):
    """Open evaluator files only after predictions for every variant are fixed."""
    roots = {}
    for group in outputs:
        label = json.loads((labels / "cases" / group / "label.json").read_text())
        if (label["case"], label["system"]) != (group, "otel-demo"):
            raise ValueError("Label mismatch")
        roots[group] = [f["service"] for f in label["faults"] if f["role"] == "required"]
    report = {}
    for variant in VARIANTS:
        summary = {"removed": sum(len(row[variant]["removed"]) for row in outputs.values())}
        for method in ("paired_lr", "error_rate"):
            records = [
                {
                    "incident": g,
                    "roots": roots[g],
                    "candidates": row[variant]["candidates"],
                    "output": row[variant][method],
                    "ranking": row[variant][method]["ranking"],
                }
                for g, row in outputs.items()
            ]
            summary[method] = {
                "rank": ranking_metrics(records),
                "decision": evaluate_decisions(records),
            }
        report[variant] = summary
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ledger", "raw", "labels", "folds", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    outputs = replay(
        json.loads(args.ledger.read_text()), args.raw, json.loads(args.folds.read_text())
    )
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "masks_PRIVATE.json").write_text(json.dumps(outputs, allow_nan=False))
    report = evaluate(outputs, args.labels)
    (args.output / "summary.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    for variant, summary in report.items():
        print(variant, summary["removed"], summary["paired_lr"]["rank"]["all_eligible"])


if __name__ == "__main__":
    main()
