import json
from dataclasses import replace

import pytest

from tracesight.features import FEATURES, extract
from tracesight.history import AttemptSpec, SemanticGateBlocked, compile_case, prefix
from tracesight.inference import infer
from tracesight.model import Term
from tracesight.pipeline import diagnose
from tracesight.ranking import ranking_metrics
from tracesight.resolve import Review
from tracesight.scoring import FrozenScorer, fit
from tracesight.telemetry import Case, Record
from tracesight.witnesses import Scope


def fixture():
    span = Record(
        "s1", "payment", "a" * 32, "b" * 16, 0, "charge", "", (0,), status="OK", duration=10
    )
    start = replace(span, source="l1", value="begin", level="INFO")
    end = replace(start, source="l2", value="done")
    case = Case(
        "fixture",
        "demo",
        (start, end),
        (span,),
        frozenset(),
        ("gateway", "payment"),
        ("logs", "spans"),
        (),
    )
    scope = Scope(case.incident, "payment", span.trace, span.span, "charge", "attempt-1")
    attempt = AttemptSpec(scope, "fixture independent attempt record", "fixture stage order")
    review = Review(
        "demo",
        "fixture",
        "l1",
        "s1",
        "payment",
        "charge",
        "begin",
        "attempt-1",
        "fixture independent attempt record",
        "v1",
        "v1",
        "fixture:1",
        "fixture reviewer",
        "handler_started",
        True,
    )
    reviews = [
        review,
        replace(review, log_source="l2", message="done", event="operation_succeeded"),
    ]
    return case, attempt, reviews


def test_compile_mask_restore():
    case, attempt, reviews = fixture()
    p = prefix(attempt.scope)
    term = Term("payment", ((p + ".entered", "yes"), (p + ".completed", "no")), 0.8, ("score",))

    def run(c):
        return infer(
            compile_case(
                c,
                reviews,
                [attempt],
                {"gateway": 0.6, "payment": 0.2},
                base_reference="fixture",
                terms=[term],
                term_sources={"score": "illustrative"},
            )
        )

    full = run(case)
    masked = run(replace(case, logs=case.logs[:1]))
    assert full["status"] == "stable" and full["compatible_states"] == 1
    assert masked["status"] == "ambiguous" and masked["compatible_states"] == 2
    assert masked["execution_facts"][p + ".completed"] == "unknown"
    assert "l2" not in masked["sources"]
    assert run(case)["comparisons"] == full["comparisons"]
    with pytest.raises(SemanticGateBlocked):
        compile_case(case, reviews, [], {}, base_reference="fixture")


def test_wrong_attempt_is_not_completion():
    case, attempt, reviews = fixture()
    reviews[1] = replace(reviews[1], attempt="other")
    result = infer(
        compile_case(
            case, reviews, [attempt], {"gateway": 0, "payment": 0}, base_reference="fixture"
        )
    )
    assert result["execution_facts"][prefix(attempt.scope) + ".completed"] == "unknown"


def test_features_preserve_unknown():
    case, _, _ = fixture()
    rows = extract(case)
    assert set(rows) == set(case.candidates)
    assert rows["gateway"]["log_count"] == 0
    assert rows["gateway"]["log_error_rate"] is None
    assert rows["payment"]["log_error_rate"] == 0
    assert rows["payment"]["duration_p95"] == 10
    assert rows["payment"]["join_fraction"] == 1


def test_scorer_round_trip_and_gate():
    pytest.importorskip("sklearn")
    case, attempt, reviews = fixture()
    rows = extract(case)
    model = fit(list(rows.values()), [0, 1], training_reference="fixture only")
    restored = FrozenScorer.from_payload(json.loads(json.dumps(model.payload())))
    assert restored.predict(rows) == model.predict(rows)
    assert restored.digest() == model.digest()
    assert (
        diagnose(case, [], [], model, history_weight=0, weight_reference="fixture")["status"]
        == "semantic_gate_blocked"
    )
    full = diagnose(case, reviews, [attempt], model, history_weight=0, weight_reference="fixture")
    masked = diagnose(
        case,
        reviews,
        [attempt],
        model,
        masked_sources=["l2"],
        history_weight=0,
        weight_reference="fixture",
    )
    assert full["compatible_states"] == 1 and masked["compatible_states"] == 2
    assert (
        full["candidates"] == masked["candidates"]
        and full["scorer_sha256"] == masked["scorer_sha256"]
    )


def test_rank_denominator():
    report = ranking_metrics(
        [
            {"incident": "a", "candidates": ["x", "y"], "roots": ["y"], "ranking": ["y", "x"]},
            {"incident": "b", "candidates": ["x", "y"], "roots": ["z"], "ranking": ["x", "y"]},
        ]
    )
    assert report["root_absent"] == 1
    assert report["all_eligible"]["top1"] == 0.5
    assert report["root_present_only"]["top1"] == 1


def test_config_rejects_labels(tmp_path):
    from tracesight.pipeline import diagnose_config

    with pytest.raises(ValueError, match="configuration"):
        diagnose_config(tmp_path, {"roots": ["payment"]}, {})


def test_progress_policy_keeps_unknown_and_scales_once():
    from tracesight.history import progress_terms

    case, attempt, reviews = fixture()
    other = replace(attempt, scope=replace(attempt.scope, attempt="attempt-2"))
    terms, _ = progress_terms((attempt, other))
    assert [term.value for term in terms] == [0.5, 0.5]
    with pytest.raises(ValueError):
        progress_terms((attempt, attempt))
    n = len(FEATURES)
    scorer = FrozenScorer((0,) * n, (0,) * (2 * n), (1,) * (2 * n), (0,) * (2 * n), 0, "fixture")
    options = {
        "history_policy": "progress_fraction_v1",
        "history_weight": 0.25,
        "weight_reference": "fixture",
    }

    def run(**kwargs):
        return diagnose(case, reviews, [attempt], scorer, **options, **kwargs)

    assert run()["score_ranges"]["payment"] == [0.5, 0.5]
    masked = run(masked_sources=["l2"])
    assert masked["score_ranges"]["payment"] == [0.5, 0.75]
    assert masked["status"] == "ambiguous"
    assert masked["execution_facts"][prefix(attempt.scope) + ".completed"] == "unknown"
    assert diagnose(case, reviews, [other], scorer, **options)["status"] == "semantic_gate_blocked"
    with pytest.raises(ValueError, match="cannot be combined"):
        run(terms=terms)


def test_completion_intervention_preserves_eligibility_and_candidates():
    from tracesight.masking import client_mask, completion_mask

    case, attempt, reviews = fixture()
    assert completion_mask(case, []) == ()
    assert completion_mask(case, reviews) == ("l2",)
    assert client_mask(case, 1, 17) == ()
    client = replace(case, spans=(replace(case.spans[0], kind="Client"),))
    assert client_mask(client, 1, 17) == ("s1",)
    assert client_mask(client, 0, 17) == ()
    with pytest.raises(ValueError):
        client_mask(client, 1.5, 17)
    n = len(FEATURES)
    scorer = FrozenScorer((0,) * n, (0,) * (2 * n), (1,) * (2 * n), (0,) * (2 * n), 0, "fixture")
    options = {
        "history_policy": "progress_fraction_v1",
        "history_weight": 0.5,
        "weight_reference": "fixture",
        "compare": True,
    }
    full = diagnose(case, reviews, [attempt], scorer, **options)
    masked = diagnose(
        case, reviews, [attempt], scorer, masked_sources=completion_mask(case, reviews), **options
    )
    assert full["candidates"] == masked["candidates"]
    assert full["controls"]["verified_success"]["stable_first"] == ["gateway"]
    assert masked["controls"]["verified_success"]["stable_first"] == []
    assert full["compatible_states"] == 1 and masked["compatible_states"] == 2
    with pytest.raises(ValueError, match="unknown span"):
        diagnose(case, reviews, [attempt], scorer, masked_spans=["invalid"], **options)


def test_weight_grid_scales_original_model_independently():
    from tracesight.history import progress_terms
    from tracesight.sensitivity import sweep

    case, attempt, reviews = fixture()
    terms, sources = progress_terms((attempt,))
    problem = compile_case(
        case,
        reviews[:1],
        [attempt],
        {"payment": 0.2, "gateway": 0.5},
        base_reference="fixture",
        terms=terms,
        term_sources=sources,
    )
    results = sweep(problem, [0, 0.25, 0.5, 1])
    assert [r["status"] for r in results] == ["stable", "stable", "ambiguous", "ambiguous"]
    assert {r["compatible_states"] for r in results} == {2}
    assert all(
        not r["complete"] and not r["stable_first"]
        for r in sweep(problem, [0, 0.5], max_assignments=1)
    )
    for invalid in ([0.1], [0, 0], [0, -1], [0, float("nan")]):
        with pytest.raises(ValueError):
            sweep(problem, invalid)
