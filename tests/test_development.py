import json
from zipfile import ZipFile

import pandas as pd
import pytest

from experiments.witness_verification.coverage import evaluate
from experiments.witness_verification.ledger import register
from experiments.witness_verification.prepare import prepare


def test_exposure(tmp_path):
    a, p = tmp_path / "audit.zip", tmp_path / "pilot.zip"
    with ZipFile(a, "w") as z:
        z.writestr("cases.csv", "name,system\na,demo\nb,demo\nc,demo\n")
    with ZipFile(p, "w") as z:
        z.writestr("tracesight/pilot_output/service_features.csv", "case\na\na\n")
    groups = register(a, p, ["b"])["groups"]
    assert [x["partition"] for x in groups] == ["development", "development", "reserved"]
    with pytest.raises(ValueError):
        register(a, p, ["absent"])


def test_separate_retrieval(tmp_path):
    case = tmp_path / "cases" / "demo"
    case.mkdir(parents=True)
    row = dict(time=pd.Timestamp("2026-01-01T03:00Z"), service_name="gateway",
               trace_id="a"*32, span_id="b"*16)
    for kind, field in [("logs", "message"), ("traces", "span_name")]:
        pd.DataFrame([{**row, field:"test"}]).to_parquet(case / f"abnormal_{kind}.parquet")
        pd.DataFrame([dict(service_name="worker")]).to_parquet(case / f"normal_{kind}.parquet")
    observed = prepare(case, "otel-demo")
    expanded = prepare(case, "otel-demo", True)
    assert observed["group_id"] != case.name
    assert observed["candidates"] == ("gateway",)
    assert expanded["candidates"] == ("gateway", "worker")
    assert expanded["contexts"] == observed["contexts"]
    label = dict(case="demo", system="otel-demo", faults=[
        dict(role="required", service="worker"), dict(role="optional", service="other")])
    (case / "label.json").write_text(json.dumps(label))
    assert prepare(case, "otel-demo", True) == expanded
    assert evaluate([json.dumps(expanded)], tmp_path)["recall"] == 1
    assert evaluate([json.dumps(observed)], tmp_path)["root_absent"] == 1
