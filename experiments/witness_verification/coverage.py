"""Evaluator-only retrieval audit. Generate the candidate file before opening labels."""
import argparse
import json
from pathlib import Path
import re

from tracesight.decision_evaluation import candidate_coverage


def evaluate(prepared, label_root):
    records = []
    for line in prepared:
        row = json.loads(line)
        name = row["incident"]
        if not re.fullmatch("[A-Za-z0-9_-]+", name):
            raise ValueError("Invalid group")
        label = json.loads((label_root / "cases" / name / "label.json").read_text())
        if label["case"] != name or label["system"] != "otel-demo":
            raise ValueError("Label mismatch")
        required = [f["service"] for f in label["faults"] if f["role"] == "required"]
        records.append((name, row["candidates"], required))
    return candidate_coverage(records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("prepared", type=Path)
    parser.add_argument("label_root", type=Path)
    args = parser.parse_args()
    with args.prepared.open() as handle:
        print(json.dumps(evaluate(handle, args.label_root)))
