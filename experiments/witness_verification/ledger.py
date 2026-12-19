"""Build a private pre-screening registry from archived identifiers only."""
import argparse
import json
import zipfile
from pathlib import Path

import pandas as pd

from tracesight.adapters import file_hash


def register(audit, pilot, reviewed=()):
    with zipfile.ZipFile(audit) as archive:
        cases = pd.read_csv(archive.open("cases.csv"), usecols=["name", "system"])
    with zipfile.ZipFile(pilot) as archive:
        features = archive.open("tracesight/pilot_output/service_features.csv")
        exposed = set(pd.read_csv(features, usecols=["case"]).case)
    reviewed = set(reviewed)
    if cases.name.isna().any() or cases.name.duplicated().any():
        raise ValueError("Invalid incident registry")
    if (exposed | reviewed) - set(cases.name):
        raise ValueError("Exposure references an unknown incident")
    rows = []
    for name, system in cases.sort_values("name").itertuples(index=False):
        rows.append(dict(group=name, system=system, pilot=name in exposed,
                         reviewed=name in reviewed, structural_audit=True,
                         partition="development" if name in exposed | reviewed else "reserved"))
    return dict(audit_sha256=file_hash(audit), pilot_sha256=file_hash(pilot), groups=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("audit", type=Path)
    parser.add_argument("pilot", type=Path)
    parser.add_argument("--reviewed", type=Path, help="Additional reviewed IDs, one per line")
    args = parser.parse_args()
    reviewed = args.reviewed.read_text().splitlines() if args.reviewed else []
    print(json.dumps(register(args.audit, args.pilot, reviewed), indent=2))
