"""Prepare private, label-free case summaries for the exposed OTel pilot."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from tracesight.resolve import resolve
from tracesight.telemetry import load_case, valid_identifier
from tracesight.adapters import file_hash
import pandas as pd


def prepare(directory, system, include_normal=False):
    inventory = set()
    references = {}
    if include_normal:
        for name in ("normal_logs.parquet", "normal_traces.parquet"):
            path = directory / name
            references[name] = file_hash(path)
            names = pd.read_parquet(path, columns=["service_name"]).service_name
            inventory.update(v.strip() for v in names if isinstance(v, str) and valid_identifier(v.strip()))
    case = load_case(directory, system, topology=inventory)
    reasons = Counter()
    payment = Counter()
    for result in resolve(case):
        reasons[result.reason] += 1
        if result.log.service == "payment" and result.log.value.strip() in {
            "Charge request received.", "Transaction complete."
        }:
            payment[result.reason] += 1
    return dict(inventory_sources=references, group_id=case.incident, incident=directory.name, hashes=case.hashes, candidates=case.candidates,
                rejected=case.rejected, contexts=reasons, payment=payment,
                conflicts=len(case.conflicts), logs=len(case.logs), spans=len(case.spans),
                certified=0, eligibility="unresolved_no_approved_rules")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("ledger", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("--include-normal", action="store_true")
    args = parser.parse_args()
    rows = json.loads(args.ledger.read_text())["groups"]
    for row in rows:
        if row["partition"] == "development" and row["pilot"] is True and row["system"] == "otel-demo":
            if not re.fullmatch(r"[A-Za-z0-9_-]+", row["group"]):
                raise ValueError("Invalid group")
            print(json.dumps(prepare(args.root / "cases" / row["group"], row["system"], args.include_normal)))
