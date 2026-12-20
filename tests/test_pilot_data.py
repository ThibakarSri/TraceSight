import json
from hashlib import sha256

import pandas as pd
import pytest

from experiments.learned_scoring.evaluate_pilot import assemble
from experiments.learned_scoring.pilot_data import pilot_groups, replay_groups
from experiments.learned_scoring.prepare_pilot import prepare
from experiments.witness_verification.pilot_links import audit, linked_calls

PILOT = dict(group="test-1", system="ts", partition="development", pilot=True)
RESERVED = dict(group="hidden", system="hs", partition="reserved", pilot=False)
LEDGER = {"groups": [PILOT, RESERVED]}


@pytest.mark.parametrize(
    "invalid",
    [
        dict(PILOT, group="../x"),
        dict(PILOT, partition="reserved"),
        PILOT,
    ],
)
def test_invalid_registry(invalid):
    with pytest.raises(ValueError):
        pilot_groups({"groups": [PILOT, invalid]})


def test_manifest_scope():
    key = sha256(b"test-1").hexdigest()
    manifest = {"cohort": "pilot", "input_hashes": {key: []}, "evidence": {key: {}}}
    assert replay_groups(LEDGER, manifest) == {"test-1": "ts"}
    with pytest.raises(ValueError):
        replay_groups(LEDGER, dict(manifest, evidence={}))
    with pytest.raises(ValueError):
        replay_groups(LEDGER, dict(manifest, cohort="otel-demo"))


def records():
    client = dict(
        time=pd.Timestamp("2026-01-01", tz="UTC"),
        service_name="gateway",
        trace_id="a" * 32,
        span_id="b" * 16,
        parent_span_id=None,
        span_name="call",
        **{"attr.span_kind": "Client"},
    )
    server = dict(
        client,
        service_name="service",
        span_id="c" * 16,
        parent_span_id=client["span_id"],
        **{"attr.span_kind": "Server"},
    )
    return client, server


def test_ambiguous_or_unrelated_parent_rejected():
    client, server = records()
    samples = [{"span_source": "test#row=1"}]
    assert linked_calls(pd.DataFrame([client, server, client]), samples) == []
    assert (
        linked_calls(pd.DataFrame([dict(client, trace_id="d" * 32), server]), samples)
        == []
    )


def test_paired_preparation_without_labels(tmp_path):
    raw, labels, prepared = [tmp_path / k for k in ("raw", "labels", "prepared")]
    path = raw / "cases" / "test-1"
    path.mkdir(parents=True)
    prepared.mkdir()
    client, server = records()
    for window in ("normal", "abnormal"):
        spans = [client, server]
        if window == "normal":
            spans.append(dict(server, service_name="normal-only", span_id="d" * 16))
        pd.DataFrame(spans).to_parquet(path / f"{window}_traces.parquet")
        pd.DataFrame([dict(server, message="event")]).to_parquet(
            path / f"{window}_logs.parquet"
        )
    _, counts = prepare((path, "ts", prepared))
    assert counts["candidates"] == 3
    assert counts["reviewable_logs"] == 1
    stats = audit(LEDGER, raw, prepared, tmp_path / "links")
    assert stats["linked_incidents"] == 1
    label = labels / "cases" / "test-1" / "label.json"
    label.parent.mkdir(parents=True)
    label.write_text(
        json.dumps(
            dict(
                case="test-1",
                system="ts",
                faults=[
                    dict(service=s, role="required") for s in ("normal-only", "missing")
                ],
            )
        )
    )
    cases, _, _, totals = assemble(LEDGER, raw, prepared, labels)
    assert totals["ts"]["any_root"] == 1 and totals["ts"]["all_roots"] == 0
    assert cases[0].rows["normal-only"]["span_count"] == 0
    assert len(cases[0].rows["service"]) == 20
    (path / "normal_logs.parquet").write_bytes(b"changed")
    with pytest.raises(ValueError, match="digest"):
        assemble(LEDGER, raw, prepared, labels)


def test_export_keeps_absent_roots_and_separate_labels(tmp_path):
    from experiments.learned_scoring.compare_observed import Incident
    from experiments.learned_scoring.evaluate_pilot import export_tables
    from tracesight.window_features import WINDOW_FEATURES

    case = Incident(
        "id", {"service": dict.fromkeys(WINDOW_FEATURES)}, frozenset(["absent"])
    )
    export_tables(tmp_path, [case], {"id": "ts"})
    features = pd.read_csv(tmp_path / "features_PRIVATE.csv")
    assert list(features.columns[3:]) == list(WINDOW_FEATURES)
    assert features.iloc[0, 3:].isna().all()
    assert pd.read_csv(tmp_path / "roots_PRIVATE.csv").required_service.tolist() == [
        "absent"
    ]
