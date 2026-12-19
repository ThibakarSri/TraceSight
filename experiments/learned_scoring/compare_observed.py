"""Compare matched development rankings and save private out-of-fold evidence."""

import argparse
import json
import re
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline

from tracesight.adapters import file_hash
from tracesight.features import FEATURES
from tracesight.ranking import summarize_ranks
from tracesight.scoring import fit
from tracesight.telemetry import load_case
from tracesight.window_features import WINDOW_FEATURES, paired_features


@dataclass(frozen=True)
class Incident:
    key: str
    rows: dict
    positives: frozenset


def pilot_groups(ledger):
    return {
        r["group"]: r["system"]
        for r in ledger["groups"]
        if r["partition"] == "development" and r["pilot"] is True
    }


def load_windows(ledger, raw, labels):
    prepared = {}
    for group, system in sorted(pilot_groups(ledger).items()):
        if system != "otel-demo":
            continue
        if not re.fullmatch(r"[A-Za-z0-9_-]+", group):
            raise ValueError("Invalid group")
        path = raw / "cases" / group
        normal = load_case(path, system, window="normal")
        case = load_case(path, system, topology=normal.candidates)
        prepared[group] = (
            case.incident,
            paired_features(case, normal),
            normal.hashes + case.hashes,
        )
    cases, hashes = [], {}
    for group, (key, rows, digests) in prepared.items():
        label = json.loads((labels / "cases" / group / "label.json").read_text())
        if (label["case"], label["system"]) != (group, "otel-demo"):
            raise ValueError("Unexpected evaluator file")
        roots = frozenset(f["service"] for f in label["faults"] if f["role"] == "required")
        if not roots:
            raise ValueError("Missing required roots")
        cases.append(Incident(key, rows, roots))
        hashes[key] = digests
    return cases, hashes


def load_archive(ledger, archive):
    """Retain original pilot feature semantics and binary targets separately."""
    if file_hash(archive) != ledger["pilot_sha256"]:
        raise ValueError("Unexpected pilot archive")
    with ZipFile(archive) as z:
        data = pd.read_csv(BytesIO(z.read("tracesight/pilot_output/service_features.csv")))
    invalid = data.service.isna() | data.service.str.strip().eq("")
    if data.loc[invalid, "target"].ne(0).any():
        raise ValueError("Unidentified positive service")
    data = data.loc[~invalid]
    groups = pilot_groups(ledger)
    if (
        set(data.case) != set(groups)
        or data.duplicated(["case", "service"]).any()
        or not data.target.isin([0, 1]).all()
        or data.service.isna().any()
    ):
        raise ValueError("Invalid development archive")
    cases = []
    for group, frame in data.groupby("case"):
        if set(frame.system) != {groups[group]}:
            raise ValueError("Mismatched pilot system")
        rows = {
            r.service: {
                k: None if pd.isna(getattr(r, k)) else float(getattr(r, k)) for k in FEATURES
            }
            for r in frame.itertuples()
        }
        cases.append(
            Incident(
                sha256(group.encode()).hexdigest(),
                rows,
                frozenset(frame.service[frame.target == 1]),
            )
        )
    return cases, int(invalid.sum())


def mask_calls(row):
    return {k: None if k.startswith("caller_") else v for k, v in row.items()}


def score_fold(train, validation, *, paired):
    """Fit all preprocessing within the fold. Prediction receives features only."""
    reference = sha256(json.dumps(sorted(c.key for c in train)).encode()).hexdigest()
    train_rows = [row for c in train for row in c.rows.values()]
    targets = [int(s in c.positives) for c in train for s in c.rows]
    models = {}
    for name, columns, schema in [
        ("base", FEATURES, "tracesight-lr-v1"),
        ("paired", WINDOW_FEATURES, "tracesight-window-lr-v2"),
    ]:
        if name == "paired" and not paired:
            continue
        x = [{k: row[k] for k in columns} for row in train_rows]
        for c in (0.1, 1.0):
            models[f"{name}_lr_{c}"] = (
                columns,
                fit(x, targets, training_reference=reference, c=c, schema=schema),
            )
    columns = WINDOW_FEATURES if paired else FEATURES
    forest = make_pipeline(
        SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True),
        RandomForestClassifier(
            n_estimators=150, min_samples_leaf=2, class_weight="balanced", random_state=42, n_jobs=1
        ),
    )
    forest.fit(pd.DataFrame(train_rows, columns=columns), targets)
    if paired:
        no_calls = [mask_calls(row) for row in train_rows]
        ablation = fit(
            no_calls, targets, training_reference=reference, c=0.1, schema="tracesight-window-lr-v2"
        )
    predictions = {}
    for key, rows in validation.items():
        scores = {
            "error_rate": {
                s: (r["log_error_rate"] or 0) + (r["span_error_rate"] or 0) for s, r in rows.items()
            }
        }
        for name, (names, model) in models.items():
            scores[name] = model.predict({s: {k: r[k] for k in names} for s, r in rows.items()})
        if paired:
            scores["without_callers"] = ablation.predict(
                {s: mask_calls(r) for s, r in rows.items()}
            )
            scores["caller_error_only"] = {s: r["caller_error_rate"] or 0 for s, r in rows.items()}
        probabilities = forest.predict_proba(pd.DataFrame(list(rows.values()), columns=columns))[
            :, 1
        ]
        scores["random_forest"] = dict(zip(rows, map(float, probabilities), strict=True))
        predictions[key] = scores
    return predictions, {name: model.payload() for name, (_, model) in models.items()}


def rank_details(case, scores):
    if set(scores) != set(case.rows):
        raise ValueError("Candidate mismatch")
    order = sorted(scores, key=lambda s: (-scores[s], s))
    root = next((s for s in order if s in case.positives), None)
    if root is None:
        return {"rank": None, "best": None, "worst": None, "scores": scores}
    higher = sum(v > scores[root] for v in scores.values())
    tied_negatives = sum(v == scores[root] and s not in case.positives for s, v in scores.items())
    return {
        "rank": order.index(root) + 1,
        "best": higher + 1,
        "worst": higher + tied_negatives + 1,
        "scores": scores,
    }


def compare(cases, *, paired, folds, groups=None):
    keys = [c.key for c in cases]
    if len(keys) != len(set(keys)) or any(not c.rows for c in cases):
        raise ValueError("Require distinct nonempty incidents")
    groups = keys if groups is None else groups
    evidence, partitions = {}, []
    for train_idx, val_idx in GroupKFold(n_splits=folds).split(keys, groups=groups):
        train = [cases[i] for i in train_idx]
        validation = [cases[i] for i in val_idx]
        predictions, models = score_fold(train, {c.key: c.rows for c in validation}, paired=paired)
        partitions.append(
            {
                "train": sorted(c.key for c in train),
                "validation": sorted(predictions),
                "models": models,
            }
        )
        for case in validation:
            evidence[case.key] = {
                name: rank_details(case, scores) for name, scores in predictions[case.key].items()
            }
    metrics = {}
    for name in next(iter(evidence.values())):
        results = [r[name] for r in evidence.values()]
        metrics[name] = summarize_ranks(r["rank"] for r in results)
        metrics[name]["tied_root_groups"] = sum(r["best"] != r["worst"] for r in results)
        for bound in ("best", "worst"):
            metrics[name][bound] = summarize_ranks(r[bound] for r in results)["all_eligible"]
    return {
        "groups": len(keys),
        "rows": sum(len(c.rows) for c in cases),
        "folds": folds,
        "metrics": metrics,
    }, {"folds": partitions, "evidence": evidence}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ledger", "raw", "labels", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    ledger = json.loads(args.ledger.read_text())
    cases, hashes = load_windows(ledger, args.raw, args.labels)
    report, private = compare(cases, paired=True, folds=len(cases))
    private["input_hashes"] = hashes
    reports = {"paired": report}
    # Evaluator-only stress test. Never use the grouping value as a feature.
    if all(len(case.positives) == 1 for case in cases):
        services = [next(iter(case.positives)) for case in cases]
        if len(set(services)) >= 2:
            reports["unseen_root_service"], stress = compare(
                cases, paired=True, folds=len(set(services)), groups=services
            )
    args.output.mkdir(parents=True, exist_ok=True)

    def save(name, value):
        (args.output / name).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")

    save("paired_PRIVATE.json", private)
    if "unseen_root_service" in reports:
        save("stress_PRIVATE.json", stress)
    if args.archive:
        archived, excluded = load_archive(ledger, args.archive)
        reports["historical"], evidence = compare(archived, paired=False, folds=5)
        reports["historical"]["blank_rows_excluded"] = excluded
        save("historical_PRIVATE.json", evidence)
    save("aggregate.json", reports)


if __name__ == "__main__":
    main()
