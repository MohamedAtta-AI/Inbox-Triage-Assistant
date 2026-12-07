import pytest
from pydantic import ValidationError

from inbox_triage.domain import Ticket, Triage


def test_ticket_accepts_the_dataset_from_key():
    loaded = Ticket.model_validate({
        "id": "T-001", "received_at": "2026-06-22T08:14:00Z", "channel": "email",
        "from": "marta.kovac@example.com", "subject": "Charged twice for June", "body": "I was charged twice.",
    })
    assert loaded.sender == "marta.kovac@example.com"


def test_triage_rejects_an_unknown_category():
    with pytest.raises(ValidationError):
        Triage(id="T-001", category="payments", priority="high", summary="s", suggested_reply="r", confidence=0.9, escalate=False)


def test_confidence_must_sit_between_zero_and_one():
    with pytest.raises(ValidationError):
        Triage(id="T-001", category="billing", priority="high", summary="s", suggested_reply="r", confidence=1.5, escalate=False)
