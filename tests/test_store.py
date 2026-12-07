from pathlib import Path

from inbox_triage.domain import Decision
from inbox_triage.store import (
    load_cached_triage, load_decisions, load_labels, load_tickets,
    save_decision,
)


def test_real_dataset_counts():
    assert len(load_tickets(Path("dataset/tickets.json"))) == 30
    assert len(load_labels(Path("dataset/labels.json"))) == 16
    assert load_labels(Path("dataset/labels.json"))["T-001"].category == "billing"


def test_second_decision_replaces_the_first(tmp_path):
    path = tmp_path / "reviews.json"
    save_decision(Decision(id="T-001", status="approved", suggested_reply="first"), path)
    save_decision(Decision(id="T-001", status="rejected", suggested_reply="second"), path)
    saved = load_decisions(path)
    assert list(saved) == ["T-001"]
    assert saved["T-001"].status == "rejected"
    assert saved["T-001"].suggested_reply == "second"


def test_missing_triage_cache_is_empty(tmp_path):
    assert load_cached_triage("T-001", tmp_path / "triage.json") is None
