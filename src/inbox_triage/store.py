import json
import threading
from pathlib import Path

from .domain import Decision, Label, Ticket, Triage


_WRITE_LOCK = threading.Lock()  # the batch worker and request threads share data/*.json


def load_tickets(path: Path = Path("dataset/tickets.json")) -> list[Ticket]:
    return [Ticket.model_validate(item) for item in json.loads(path.read_text(encoding="utf-8"))]


def load_labels(path: Path = Path("dataset/labels.json")) -> dict[str, Label]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {label.id: label for label in (Label.model_validate(row) for row in data["labels"])}


def _read_map(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def load_decisions(path: Path = Path("data/reviews.json")) -> dict[str, Decision]:
    return {key: Decision.model_validate(value) for key, value in _read_map(path).items()}


def save_decision(decision: Decision, path: Path = Path("data/reviews.json")) -> None:
    with _WRITE_LOCK:
        _update(path, decision.id, decision.model_dump(mode="json"))


def _update(path: Path, key: str, value: dict | None) -> None:
    records = _read_map(path)
    if value is None:
        records.pop(key, None)
    else:
        records[key] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_cached_triage(ticket_id: str, path: Path = Path("data/triage.json")) -> Triage | None:
    value = _read_map(path).get(ticket_id)
    return Triage.model_validate(value) if value is not None else None


def save_triage(result: Triage, path: Path = Path("data/triage.json")) -> None:
    with _WRITE_LOCK:
        _update(path, result.id, result.model_dump(mode="json"))


def load_all_triage(path: Path = Path("data/triage.json")) -> dict[str, Triage]:
    return {key: Triage.model_validate(value) for key, value in _read_map(path).items()}


def delete_cached_triage(ticket_id: str, path: Path = Path("data/triage.json")) -> None:
    if not path.exists():
        return
    with _WRITE_LOCK:
        _update(path, ticket_id, None)
