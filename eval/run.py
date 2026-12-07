import json
import sys
from pathlib import Path

from inbox_triage.domain import Label, Ticket, Triage
from inbox_triage.llm import complete
from inbox_triage.store import load_labels, load_tickets
from inbox_triage.triage import fallback, triage


def build_results(
    predictions: list[Triage], labels: dict[str, Label], ticket_count: int,
) -> dict:
    if len(predictions) != ticket_count:
        raise ValueError(f"Expected {ticket_count} predictions, received {len(predictions)}")
    by_id = {prediction.id: prediction for prediction in predictions}
    denominator = len(labels)
    if denominator:
        category_correct = sum(
            ticket_id in by_id and by_id[ticket_id].category == label.category
            for ticket_id, label in labels.items()
        )
        priority_correct = sum(
            ticket_id in by_id and by_id[ticket_id].priority == label.priority
            for ticket_id, label in labels.items()
        )
        category_accuracy = category_correct / denominator
        priority_agreement = priority_correct / denominator
    else:
        category_accuracy = 0.0
        priority_agreement = 0.0
    return {
        "metrics": {
            "category_accuracy": category_accuracy,
            "priority_agreement": priority_agreement,
        },
        "predictions": [prediction.model_dump(mode="json") for prediction in predictions],
    }


def predict_all(tickets: list[Ticket], complete_fn) -> tuple[list[Triage], dict[str, int]]:
    """Triage every ticket. A ticket whose model call still fails after the SDK's
    retries gets an escalated fallback, so one slow request can't sink the run."""
    stats = {"model_calls": 0, "model_failures": 0, "tickets_failed": 0}

    def counted(messages):
        stats["model_calls"] += 1
        try:
            return complete_fn(messages)
        except Exception:
            stats["model_failures"] += 1
            raise

    predictions = []
    for ticket in tickets:
        try:
            predictions.append(triage(ticket, counted))
        except Exception as exc:  # transport error that survived retries
            stats["tickets_failed"] += 1
            print(f"{ticket.id}: model call failed ({type(exc).__name__}: {exc}); using fallback", file=sys.stderr)
            predictions.append(fallback(ticket, "Model call failed; needs manual triage."))
    return predictions, stats


def main(
    tickets_path: Path = Path("dataset/tickets.json"),
    labels_path: Path = Path("dataset/labels.json"),
    output_path: Path = Path("eval/results.json"),
) -> int:
    tickets = load_tickets(tickets_path)
    predictions, stats = predict_all(tickets, complete)
    if stats["model_calls"] == stats["model_failures"]:
        print("No model call succeeded; check LLM_BASE_URL, LLM_MODEL and LLM_API_KEY. Not writing results.", file=sys.stderr)
        return 1
    results = build_results(predictions, load_labels(labels_path), ticket_count=len(tickets))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    metrics = results["metrics"]
    print(
        f"Wrote {output_path}: {len(predictions)} predictions, "
        f"category_accuracy={metrics['category_accuracy']:.4f}, priority_agreement={metrics['priority_agreement']:.4f}, "
        f"model_calls={stats['model_calls']}, failed_calls={stats['model_failures']}, fallback_tickets={stats['tickets_failed']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
