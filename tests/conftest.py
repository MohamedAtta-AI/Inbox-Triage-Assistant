from inbox_triage.domain import Ticket


def ticket(**overrides):
    data = {
        "id": "T-001", "received_at": "2026-06-22T08:14:00Z", "channel": "email",
        "from": "marta.kovac@example.com", "subject": "Charged twice", "body": "I was charged twice.",
    }
    data.update(overrides)
    return Ticket.model_validate(data)
