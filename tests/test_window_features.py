"""Scope, tie, leakage and paired-window regression checks."""

import json
from dataclasses import replace

import pytest

from tracesight.ranking import summarize_ranks
from tracesight.telemetry import Case, Record
from tracesight.window_features import WINDOW_FEATURES, paired_features


def windows():
    client = Record(
        "c", "gateway", "a" * 32, "b" * 16, 1, "pay", "Client", (0,), status="Ok", duration=10
    )
    server = replace(
        client, source="s", service="payment", span="c" * 16, parent=client.span, kind="Server"
    )
    normal = Case(
        "id", "demo", (), (client, server), frozenset(), ("gateway", "payment"), ("a", "b"), ()
    )
    current = replace(normal, spans=(replace(client, status="Error", duration=50),))
    return current, normal


def test_caller_evidence_survives_missing_server():
    case, normal = windows()
    row = paired_features(case, normal)["payment"]
    assert tuple(row) == WINDOW_FEATURES
    assert row["span_count"] == 0
    assert row["span_error_rate"] is None
    assert row["caller_error_change"] == 1
    assert row["caller_p95_change"] > 0
    assert row["span_share_change"] == -0.5
    assert row["log_share_change"] is None


def test_ambiguous_route_has_no_evidence():
    case, normal = windows()
    other = replace(normal.spans[1], service="worker", span="d" * 16)
    normal = replace(normal, spans=normal.spans + (other,))
    assert paired_features(case, normal)["payment"]["caller_error_rate"] is None


def test_cross_trace_join_rejected():
    case, normal = windows()
    server = replace(normal.spans[1], trace="d" * 32)
    rows = paired_features(case, replace(normal, spans=(normal.spans[0], server)))
    assert rows["payment"]["caller_count"] == 0


def test_window_mismatch_rejected():
    case, normal = windows()
    with pytest.raises(ValueError, match="same incident"):
        paired_features(case, replace(normal, incident="other"))
    with pytest.raises(ValueError, match="union"):
        paired_features(replace(case, candidates=("gateway",)), normal)


def test_cutoffs_include_absent_roots():
    scores = summarize_ranks([1, 2, 3, 5, None])
    assert scores["all_eligible"]["top2"] == 0.4
    assert scores["all_eligible"]["top5"] == 0.8
    assert scores["root_present_only"]["top5"] == 1
    assert summarize_ranks([])["all_eligible"]["top2"] is None
    with pytest.raises(ValueError):
        summarize_ranks([0])


def test_paired_scorer_integration(tmp_path):
    pytest.importorskip("sklearn")
    import pandas as pd

    from tracesight.pipeline import diagnose_config
    from tracesight.scoring import fit

    case, normal = windows()
    for window, data in (("normal", normal), ("abnormal", case)):
        common = {
            "time": pd.Timestamp("2026-01-01T00:00Z"),
            "service_name": "gateway",
            "trace_id": "a" * 32,
            "span_id": "b" * 16,
        }
        pd.DataFrame([dict(common, message="test")]).to_parquet(tmp_path / f"{window}_logs.parquet")
        spans = [
            {
                "time": common["time"],
                "service_name": r.service,
                "span_name": r.value,
                "trace_id": r.trace,
                "span_id": r.span,
                "parent_span_id": r.parent,
                "attr.span_kind": r.kind,
                "attr.status_code": r.status,
                "duration": r.duration,
            }
            for r in data.spans
        ]
        pd.DataFrame(spans).to_parquet(tmp_path / f"{window}_traces.parquet")
    rows = paired_features(case, normal)
    model = fit(
        list(rows.values()), [0, 1], training_reference="fixture", schema="tracesight-window-lr-v2"
    )
    config = {
        "system": "demo",
        "inventory": [],
        "reviews": [],
        "attempts": [],
        "terms": [],
        "term_sources": {},
        "history_weight": 0,
        "weight_reference": "fixture",
    }

    def run():
        return diagnose_config(tmp_path, config, json.loads(json.dumps(model.payload())))

    first = run()
    for service, detail in first["observed_explanations"].items():
        assert detail["intercept"] + sum(detail["contributions"].values()) == pytest.approx(
            detail["log_odds"]
        )
        assert detail["score"] == first["observed_scores"][service]
    (tmp_path / "label.json").write_text("invalid evaluator data")
    assert run()["observed_scores"] == first["observed_scores"]
    assert first["candidates"] == ["gateway", "payment"]
    assert first["status"] == "semantic_gate_blocked"
    assert first["stable_first"] == []


def test_evaluator_ties_and_group_isolation():
    pytest.importorskip("sklearn")
    from experiments.learned_scoring.compare_observed import (
        Incident,
        compare,
        rank_details,
    )
    from tracesight.features import extract

    case, _ = windows()
    cases = [Incident(str(i), extract(case), frozenset(["payment"])) for i in range(4)]
    ties = rank_details(cases[0], {"gateway": 0.5, "payment": 0.5})
    assert (ties["best"], ties["rank"], ties["worst"]) == (1, 2, 2)
    _, details = compare(cases, paired=False, folds=2, groups=["a", "a", "b", "b"])
    for fold in details["folds"]:
        assert not set(fold["train"]) & set(fold["validation"])
        assert set(fold["validation"]) in ({"0", "1"}, {"2", "3"})
