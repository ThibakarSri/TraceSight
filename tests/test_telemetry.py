import pandas as pd
import pytest

from tracesight.telemetry import load_case
from tracesight.decision_evaluation import candidate_coverage


def write(path, **changes):
    row = dict(service_name=" Pay ", trace_id="A"*32, span_id="b"*16,
               time=pd.Timestamp("2026-05-01T05:30:00+05:30"))
    log = dict(row, message="begin")
    span = dict(row, span_name=" charge ", **changes)
    pd.DataFrame([log, log, dict(log, service_name="frontend", span_id="0"*16)]).to_parquet(
        path / "abnormal_logs.parquet")
    pd.DataFrame([span, span]).to_parquet(path / "abnormal_traces.parquet")
    return span


def test_load(tmp_path):
    write(tmp_path)
    (tmp_path / "label.json").write_text("invalid")
    case = load_case(tmp_path, "demo", services={"Pay": "payment"}, topology=["gateway"])
    assert case.candidates == ("frontend", "gateway", "payment")
    assert case.logs[1].key is None
    assert case.logs[0].key == case.spans[0].key == ("payment", "a"*32, "b"*16)
    assert case.logs[0].copies == (0, 1) and len(case.spans) == 1
    assert case.spans[0].value == "charge"
    assert case.logs[0].time_ns == pd.Timestamp("2026-05-01T00:00:00Z").value
    assert case.hashes[0] in case.logs[0].source


def test_conflicting_span(tmp_path):
    span = write(tmp_path)
    pd.DataFrame([span, dict(span, duration=2)]).to_parquet(tmp_path / "abnormal_traces.parquet")
    case = load_case(tmp_path, "demo")
    assert case.logs[0].key in case.conflicts


def test_bad_schema(tmp_path):
    write(tmp_path)
    pd.DataFrame().to_parquet(tmp_path / "abnormal_logs.parquet")
    with pytest.raises(ValueError, match="missing"):
        load_case(tmp_path, "demo")


def test_coverage():
    result = candidate_coverage([("a", ["x"], ["X", "y"]), ("b", [], ["z"])], {"X":"x"})
    assert result == dict(incidents=2, any_root=1, all_roots=0, root_absent=1,
                          found=1, required=3, recall=1/3)
    with pytest.raises(ValueError):
        candidate_coverage([("a", [], ["z"])]*2)
    assert candidate_coverage([])["recall"] is None


def test_review_binding(tmp_path):
    from dataclasses import replace
    from tracesight.resolve import resolve, Review
    from tracesight.witnesses import constraints_for

    span = write(tmp_path)
    assert next(resolve(load_case(tmp_path, "demo"))).reason == "ambiguous_context"
    pd.DataFrame([span]).to_parquet(tmp_path / "abnormal_traces.parquet")
    case = load_case(tmp_path, "demo")
    review = Review("demo", case.incident, case.logs[0].source, case.spans[0].source,
                    "Pay", "charge", "begin", "A1", "fixture audit", "rev1", "rev1",
                    "fixture:1", "fixture reviewer", "handler_started", True)
    event = next(resolve(case, [review])).witness
    assert constraints_for(event.scope, "p", [event])[0].variables == ("p.entered",)
    assert not constraints_for(replace(event.scope, attempt="A2"), "p", [event])
    for changes in (dict(attempt=""), dict(incident="other"), dict(source_revision="rev2"),
                    dict(approved=False), dict(span_source="other"), dict(operation="pay"),
                    dict(attempt_reference=" "), dict(system="other"), dict(message="other")):
        assert next(resolve(case, [replace(review, **changes)])).witness is None
    assert next(resolve(case, [review, review])).reason == "ambiguous_review"
    assert next(resolve(case)).witness is None
    assert list(resolve(case))[1].reason == "invalid_context"
