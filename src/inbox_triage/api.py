import threading
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .domain import Decision, Ticket, Triage
from .llm import complete as real_complete
from .store import (
    delete_cached_triage, load_all_triage, load_cached_triage, load_decisions,
    load_tickets, save_decision, save_triage,
)
from .triage import triage


ROOT = Path(__file__).resolve().parent
TICKETS_PATH = Path("dataset/tickets.json")
REVIEWS_PATH = Path("data/reviews.json")
TRIAGE_CACHE_PATH = Path("data/triage.json")

VIEWS = {
    "review": "To review",
    "approved": "Approved",
    "rejected": "Rejected",
    "all": "All",
}
FINAL = {"approved", "rejected"}


def _when(value: str) -> str:
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return value
    return stamp.strftime("%d %b, %H:%M").lstrip("0")


def _in_view(view: str, decision: Decision | None) -> bool:
    status = decision.status if decision else None
    if view == "review":
        return status not in FINAL
    if view in FINAL:
        return status == view
    return True


def create_app(
    complete=real_complete,
    tickets_path: Path = TICKETS_PATH,
    reviews_path: Path = REVIEWS_PATH,
    triage_path: Path = TRIAGE_CACHE_PATH,
) -> FastAPI:
    app = FastAPI(title="Inbox Triage")
    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
    templates = Jinja2Templates(directory=ROOT / "templates")
    templates.env.filters["when"] = _when
    batch = {"running": False, "done": 0, "total": 0, "failed": 0}
    batch_lock = threading.Lock()

    def run_batch(pending: list[Ticket]) -> None:
        for ticket in pending:
            try:
                if load_cached_triage(ticket.id, triage_path) is None:
                    save_triage(triage(ticket, complete), triage_path)
            except Exception:  # model down for this one; leave it untriaged
                batch["failed"] += 1
            batch["done"] += 1
        batch["running"] = False

    def find_ticket(ticket_id: str) -> Ticket:
        ticket = next((item for item in load_tickets(tickets_path) if item.id == ticket_id), None)
        if ticket is None:
            raise HTTPException(status_code=404, detail="Ticket not found")
        return ticket

    def inbox_context(view: str, current_id: str | None = None) -> dict:
        if view not in VIEWS:
            view = "review"
        tickets = load_tickets(tickets_path)
        decisions = load_decisions(reviews_path)
        counts = {key: sum(_in_view(key, decisions.get(t.id)) for t in tickets) for key in VIEWS}
        visible = [t for t in tickets if _in_view(view, decisions.get(t.id)) or t.id == current_id]
        return {
            "view": view,
            "views": VIEWS,
            "counts": counts,
            "tickets": visible,
            "total": len(tickets),
            "decisions": decisions,
            "triaged": load_all_triage(triage_path),
            "current_id": current_id,
            "all_tickets": tickets,
            "batch": dict(batch),
        }

    @app.post("/api/triage", response_model=Triage)
    def triage_ticket(ticket: Ticket):
        return triage(ticket, complete)

    @app.get("/", response_class=HTMLResponse)
    def queue(request: Request, view: str = "review"):
        return templates.TemplateResponse(request, "queue.html", inbox_context(view))

    @app.post("/triage-all")
    def triage_all(view: str = Form("review"), wait: bool = False):
        with batch_lock:
            if not batch["running"]:
                cached = load_all_triage(triage_path)
                pending = [t for t in load_tickets(tickets_path) if t.id not in cached]
                batch.update(running=bool(pending), done=0, total=len(pending), failed=0)
                if pending:
                    worker = threading.Thread(target=run_batch, args=(pending,), daemon=True)
                    worker.start()
                    if wait:  # used by tests
                        worker.join()
        return RedirectResponse(url=f"/?view={view}", status_code=303)

    @app.get("/tickets/{ticket_id}", response_class=HTMLResponse)
    def ticket_detail(request: Request, ticket_id: str, view: str = "review", saved: str | None = None):
        ticket = find_ticket(ticket_id)
        result = load_cached_triage(ticket_id, triage_path)
        model_error = None
        if result is None:
            try:
                result = triage(ticket, complete)
                save_triage(result, triage_path)
            except Exception as exc:  # model unreachable or timed out; show it, don't cache it
                model_error = f"{type(exc).__name__}: {exc}"
        context = inbox_context(view, current_id=ticket_id)
        decisions = context["decisions"]
        ids = [t.id for t in context["all_tickets"]]
        start = ids.index(ticket_id)
        next_id = next(
            (i for i in ids[start + 1:] + ids[:start] if decisions.get(i) is None or decisions[i].status not in FINAL),
            None,
        )
        context.update({
            "ticket": ticket,
            "triage": result,
            "model_error": model_error,
            "decision": decisions.get(ticket_id),
            "saved": saved,
            "next_id": next_id,
        })
        return templates.TemplateResponse(request, "ticket.html", context)

    def back(ticket_id: str, view: str, saved: str) -> RedirectResponse:
        return RedirectResponse(url=f"/tickets/{ticket_id}?view={view}&saved={saved}", status_code=303)

    @app.post("/tickets/{ticket_id}/edit")
    def edit(ticket_id: str, suggested_reply: str = Form(...), view: str = Form("review")):
        find_ticket(ticket_id)
        save_decision(Decision(id=ticket_id, status="draft", suggested_reply=suggested_reply), reviews_path)
        return back(ticket_id, view, "draft")

    @app.post("/tickets/{ticket_id}/decision")
    def decide(
        ticket_id: str,
        status: Literal["approved", "rejected"] = Form(...),
        suggested_reply: str = Form(...),
        view: str = Form("review"),
    ):
        find_ticket(ticket_id)
        save_decision(Decision(id=ticket_id, status=status, suggested_reply=suggested_reply), reviews_path)
        return back(ticket_id, view, status)

    @app.post("/tickets/{ticket_id}/retriage")
    def retriage(ticket_id: str, view: str = Form("review")):
        find_ticket(ticket_id)
        delete_cached_triage(ticket_id, triage_path)
        return RedirectResponse(url=f"/tickets/{ticket_id}?view={view}", status_code=303)

    return app


app = create_app()
