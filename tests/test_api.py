import json
from pathlib import Path

from fastapi.testclient import TestClient

from inbox_triage.api import create_app


VALID = json.dumps({
    "category": "billing", "priority": "high", "summary": "Duplicate June charge.",
    "suggested_reply": "I will look at the two invoices.", "confidence": 0.9,
})


def test_post_ticket_returns_triage():
    app = create_app(complete=lambda messages: VALID)
    client = TestClient(app)
    response = client.post("/api/triage", json={
        "id": "T-001", "received_at": "2026-06-22T08:14:00Z", "channel": "email",
        "from": "marta.kovac@example.com", "subject": "Charged twice", "body": "I was charged twice.",
    })
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == "T-001"
    assert body["category"] == "billing"
    assert body["escalate"] is False


def test_queue_does_not_call_the_model(tmp_path):
    calls = {"n": 0}
    def complete(messages):
        calls["n"] += 1
        return VALID
    app = create_app(complete=complete, tickets_path=Path("dataset/tickets.json"), reviews_path=tmp_path / "reviews.json", triage_path=tmp_path / "triage.json")
    response = TestClient(app).get("/")
    assert response.status_code == 200
    assert "T-001" in response.text
    assert "T-030" in response.text
    assert calls["n"] == 0


def test_ticket_page_shows_triage_and_caches_it(tmp_path):
    calls = {"n": 0}
    def complete(messages):
        calls["n"] += 1
        return VALID
    triage_path = tmp_path / "triage.json"
    app = create_app(complete=complete, tickets_path=Path("dataset/tickets.json"), reviews_path=tmp_path / "reviews.json", triage_path=triage_path)
    client = TestClient(app)
    first = client.get("/tickets/T-001")
    second = client.get("/tickets/T-001")
    assert "Duplicate June charge." in first.text
    assert "Approve" in first.text
    assert "Reject" in first.text
    assert calls["n"] == 1
    assert "billing" in second.text


def test_second_decision_replaces_the_saved_reply(tmp_path):
    reviews = tmp_path / "reviews.json"
    app = create_app(complete=lambda messages: VALID, tickets_path=Path("dataset/tickets.json"), reviews_path=reviews, triage_path=tmp_path / "triage.json")
    client = TestClient(app)
    client.post("/tickets/T-001/decision", data={"status": "approved", "suggested_reply": "first"}, follow_redirects=False)
    client.post("/tickets/T-001/decision", data={"status": "rejected", "suggested_reply": "second"}, follow_redirects=False)
    saved = json.loads(reviews.read_text(encoding="utf-8"))
    assert len(saved) == 1
    assert saved["T-001"]["status"] == "rejected"
    assert saved["T-001"]["suggested_reply"] == "second"


def _client(tmp_path, complete=lambda messages: VALID):
    app = create_app(complete=complete, tickets_path=Path("dataset/tickets.json"), reviews_path=tmp_path / "reviews.json", triage_path=tmp_path / "triage.json")
    return TestClient(app)


def test_edit_saves_a_draft_without_deciding(tmp_path):
    client = _client(tmp_path)
    response = client.post("/tickets/T-002/edit", data={"suggested_reply": "edited text"}, follow_redirects=False)
    assert response.status_code == 303
    saved = json.loads((tmp_path / "reviews.json").read_text(encoding="utf-8"))
    assert saved["T-002"]["status"] == "draft"
    assert saved["T-002"]["suggested_reply"] == "edited text"
    page = client.get("/tickets/T-002?saved=draft")
    assert "edited text" in page.text
    assert "Draft saved" in page.text


def test_filters_split_decided_and_open_tickets(tmp_path):
    client = _client(tmp_path)
    client.post("/tickets/T-001/decision", data={"status": "approved", "suggested_reply": "ok"})
    approved = client.get("/?view=approved").text
    to_review = client.get("/?view=review").text
    assert 'href="/tickets/T-001' in approved
    assert 'href="/tickets/T-002' not in approved
    assert 'href="/tickets/T-001' not in to_review


def test_invalid_decision_is_rejected(tmp_path):
    response = _client(tmp_path).post("/tickets/T-001/decision", data={"status": "sent", "suggested_reply": "x"})
    assert response.status_code == 422


def test_unknown_ticket_is_404(tmp_path):
    assert _client(tmp_path).get("/tickets/T-999").status_code == 404


def test_model_outage_renders_an_error_and_is_not_cached(tmp_path):
    def down(messages):
        raise ConnectionError("model offline")
    client = _client(tmp_path, complete=down)
    page = client.get("/tickets/T-001")
    assert page.status_code == 200
    assert "Triage didn" in page.text
    assert "model offline" in page.text
    assert not (tmp_path / "triage.json").exists()


def test_retriage_drops_the_cache(tmp_path):
    calls = {"n": 0}
    def complete(messages):
        calls["n"] += 1
        return VALID
    client = _client(tmp_path, complete=complete)
    client.get("/tickets/T-001")
    client.post("/tickets/T-001/retriage")
    assert calls["n"] == 2


def test_triage_all_fills_the_cache_in_the_background(tmp_path):
    calls = {"n": 0}
    def complete(messages):
        calls["n"] += 1
        return VALID
    client = _client(tmp_path, complete=complete)
    response = client.post("/triage-all?wait=true", data={"view": "all"}, follow_redirects=False)
    assert response.status_code == 303
    cached = json.loads((tmp_path / "triage.json").read_text(encoding="utf-8"))
    assert len(cached) == 30
    assert 0 < calls["n"] <= 30  # guarded tickets skip the model
    assert "All 30 messages are triaged" in client.get("/").text
