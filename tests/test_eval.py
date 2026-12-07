import json

import pytest

from inbox_triage.domain import Label, Triage
from eval.run import build_results, main


VALID = json.dumps({
    "category": "billing", "priority": "high", "summary": "Duplicate June charge.",
    "suggested_reply": "I will look at the two invoices.", "confidence": 0.9,
})


def test_unlabeled_predictions_stay_out_of_the_denominator():
    labels = {"T-001": Label(id="T-001", category="billing", priority="high")}
    predictions = [
        Triage(id="T-001", category="billing", priority="low", summary="s", suggested_reply="r", confidence=0.9, escalate=False),
        Triage(id="T-002", category="bug", priority="high", summary="s", suggested_reply="r", confidence=0.9, escalate=False),
    ]
    results = build_results(predictions, labels, ticket_count=2)
    assert results["metrics"]["category_accuracy"] == 1.0
    assert results["metrics"]["priority_agreement"] == 0.0
    assert len(results["predictions"]) == 2


def test_missing_labeled_prediction_counts_as_a_miss():
    labels = {
        "T-001": Label(id="T-001", category="billing", priority="high"),
        "T-002": Label(id="T-002", category="bug", priority="urgent"),
    }
    predictions = [Triage(id="T-001", category="billing", priority="high", summary="s", suggested_reply="r", confidence=0.9, escalate=False)]
    results = build_results(predictions, labels, ticket_count=1)
    assert results["metrics"]["category_accuracy"] == 0.5


def test_count_mismatch_raises():
    with pytest.raises(ValueError):
        build_results([], {}, ticket_count=30)


def test_main_triages_all_tickets_and_calls_model_for_non_guarded(monkeypatch, tmp_path):
    calls = {"n": 0}
    def fake(messages):
        calls["n"] += 1
        return VALID
    monkeypatch.setattr("eval.run.complete", fake)
    output = tmp_path / "results.json"
    main(output_path=output)
    result = json.loads(output.read_text(encoding="utf-8"))
    assert calls["n"] > 0
    assert len(result["predictions"]) == 30


def test_one_failed_model_call_falls_back_and_the_run_still_succeeds(monkeypatch, tmp_path):
    calls = {"n": 0}
    def flaky(messages):
        calls["n"] += 1
        if calls["n"] == 1:
            raise TimeoutError("endpoint busy")
        return VALID
    monkeypatch.setattr("eval.run.complete", flaky)
    output = tmp_path / "results.json"
    assert main(output_path=output) == 0
    predictions = json.loads(output.read_text(encoding="utf-8"))["predictions"]
    assert len(predictions) == 30
    failed = [p for p in predictions if p["summary"] == "Model call failed; needs manual triage."]
    assert len(failed) == 1 and failed[0]["escalate"] is True


def test_unreachable_model_exits_non_zero_without_writing(monkeypatch, tmp_path):
    def down(messages):
        raise ConnectionError("refused")
    monkeypatch.setattr("eval.run.complete", down)
    output = tmp_path / "results.json"
    assert main(output_path=output) == 1
    assert not output.exists()
