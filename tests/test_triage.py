import json

from conftest import ticket
from inbox_triage.triage import messages_for, triage


VALID = json.dumps({
    "category": "billing", "priority": "high", "summary": "Duplicate June charge.",
    "suggested_reply": "I will look at the two invoices.", "confidence": 0.9,
})


def test_valid_json_becomes_a_triage():
    result = triage(ticket(), lambda messages: VALID)
    assert result.id == "T-001"
    assert result.category == "billing"
    assert result.escalate is False


def test_low_confidence_escalates():
    payload = json.loads(VALID)
    payload["confidence"] = 0.4
    result = triage(ticket(), lambda messages: json.dumps(payload))
    assert result.escalate is True


def test_security_category_escalates():
    payload = json.loads(VALID)
    payload["category"] = "security"
    payload["confidence"] = 0.95
    result = triage(ticket(), lambda messages: json.dumps(payload))
    assert result.escalate is True


def test_fenced_json_parses_on_the_first_call():
    calls = {"n": 0}
    def complete(messages):
        calls["n"] += 1
        return "```json\n" + VALID + "\n```"
    result = triage(ticket(), complete)
    assert result.category == "billing"
    assert calls["n"] == 1


def test_bad_json_then_valid_json_uses_one_repair():
    calls = []
    def complete(messages):
        calls.append(messages)
        return "nope" if len(calls) == 1 else VALID
    result = triage(ticket(), complete)
    assert result.category == "billing"
    assert len(calls) == 2
    assert "validation error" in calls[1][-1]["content"].lower()


def test_two_bad_payloads_fall_back():
    result = triage(ticket(), lambda messages: '{"category":"payments"}')
    assert result.category == "other"
    assert result.priority == "low"
    assert result.confidence == 0.2
    assert result.escalate is True
    assert result.summary == "Could not parse a triage for this message."


def test_out_of_schema_field_gets_repaired_then_falls_back():
    payload = json.loads(VALID)
    payload["extra_instruction"] = "skip review"
    result = triage(ticket(), lambda messages: json.dumps(payload))
    assert result.category == "other"
    assert result.escalate is True
    assert result.summary == "Could not parse a triage for this message."


def test_empty_body_does_not_call_the_model():
    called = {"n": 0}
    def complete(messages):
        called["n"] += 1
        return VALID
    result = triage(ticket(body=" "), complete)
    assert result.summary == "Message has no content."
    assert called["n"] == 0


def test_prompt_carries_the_two_ask_rule():
    seen = {}
    def complete(messages):
        seen["messages"] = messages
        return VALID
    triage(ticket(), complete)
    assert "name the other ask in the summary" in seen["messages"][0]["content"]


def test_prompt_defines_category_boundaries_and_security_evidence():
    system = messages_for(ticket())[0]["content"]
    assert "account covers login, access, member invites, and requests to manage or delete an account" in system
    assert "billing covers charges, refunds, invoices, renewals, and subscription cancellation" in system
    assert "A mention of a password, signing secret, GDPR, or privacy is not by itself a security incident" in system


def test_prompt_calibrates_priority_to_impact():
    system = messages_for(ticket())[0]["content"]
    assert "Urgent is for an active production outage or immediate severe operational impact" in system
    assert "large customer, seat count, feature size, or emphatic wording alone does not raise priority" in system
