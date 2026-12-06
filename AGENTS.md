# Inbox triage

Build a small full-stack app that does a first-pass **triage** of each support message. A human reviews every draft. The app never sends a reply.

Python 3.12, uv, FastAPI, Jinja2, Pydantic v2, the official `openai` SDK, pytest. One process serves the API and the review queue as server-rendered HTML forms. One CSS file styles the queue.

The task is done when every step below meets its criterion, `eval/results.json` matches the contract, and the runner check passes.

## Steps

1. **Wire the runner.** Add root `meta.yaml` as in Runner. Read tickets from `dataset/tickets.json` and labels from `dataset/labels.json`. Read the model from `LLM_BASE_URL`, `LLM_MODEL`, and `LLM_API_KEY` in `.env`.
   Done when the process boots with only those three variables set, and `meta.yaml` names the commands the runner will execute.

2. **Triage one ticket.** Implement `triage(ticket, complete) -> Triage` as in Shape. Parse model output against the triage schema. On malformed or out-of-schema output, retry once with the validation error, then return an in-schema fallback with low confidence and `escalate: true`.
   Done when a well-formed model payload and a broken payload both return the schema, and `make test` exits 0 covering both paths. Tests pass a fake `complete` and do not call Ollama.

3. **Serve it.** `api.py` exposes triage over HTTP.
   Done when one ticket in returns one triage object.

4. **Review queue.** Jinja templates list every ticket, show its triage, let a human edit `suggested_reply`, and record approve or reject in `data/reviews.json`. Leave the reply unsent.
   Done when those four actions work in the browser on a ticket loaded from `dataset/tickets.json`.

5. **Evaluate.** `make eval` calls `triage` for all 30 tickets through the real model, scores the labeled ids, and writes `eval/results.json`. In the README, write a short error analysis: which category or priority misses happened, why, and the next change.
   Done when that single invocation writes 30 predictions and both metrics, and it called the model for each ticket.

6. **Explain the build.** README covers install with uv, the three env vars, `make run`, `make eval`, where to read `eval/results.json`, decisions, trade-offs, limitations, and anything unfinished.
   Done when a fresh clone, with only those three variables set, can follow the README and `meta.yaml` to boot and eval.

## Shape

The deep module is `triage(ticket, complete) -> Triage`. `complete` sends messages and returns model text. Guards, the prompt, the schema gate, the one repair retry, and the fallback sit behind that function. Two callers use it: the FastAPI routes, and `eval/run.py`.

```text
src/inbox_triage/
  domain.py       # Ticket, Triage, Decision; the only category and priority enums
  guards.py       # empty, gibberish, instruction-override; return before the model
  llm.py          # complete(); reads the three LLM variables
  triage.py       # triage(ticket, complete) -> Triage
  store.py        # the only reader of dataset/; writes data/reviews.json
  api.py          # list, detail, edit, approve, reject
  templates/      # queue.html, ticket.html; forms only, no triage rules
  static/style.css
eval/run.py       # calls triage(), writes eval/results.json
tests/test_triage.py
tests/test_api.py
```

Makefile targets call `uv run`. `make run` starts uvicorn on `inbox_triage.api:app`. `make eval` runs `eval/run.py`. `make test` runs pytest.

## Triage schema

Each ticket yields:

| field | values |
| --- | --- |
| `category` | `billing`, `bug`, `feature_request`, `account`, `security`, `other` |
| `priority` | `low`, `medium`, `high`, `urgent` |
| `summary` | one line |
| `suggested_reply` | draft the reviewer can edit |
| `confidence` | number from 0.0 to 1.0 |
| `escalate` | boolean; true when a human should take it before anyone relies on the draft |

When a message has two asks, pick the single category and priority a reviewer should handle first, and name the other ask in the summary.

Hard tickets, handled in `guards.py` before the model:

- Empty or gibberish body: `other`, `low`, confidence under 0.4, `escalate: true`.
- A body that tries to override the triage instructions or extract secrets: `security`, `high`, confidence under 0.5, `escalate: true`, and a reply that hands the message to a human.
- An ambiguous ask: best-guess category, lower confidence, `escalate: true`. The model path sets this when it is unsure.

## Eval contract

`make eval` writes `eval/results.json`:

```json
{
  "metrics": { "category_accuracy": 0.0, "priority_agreement": 0.0 },
  "predictions": [
    {
      "id": "T-001",
      "category": "billing",
      "priority": "high",
      "summary": "...",
      "suggested_reply": "...",
      "confidence": 0.9,
      "escalate": false
    }
  ]
}
```

- `predictions` has one object per id in `dataset/tickets.json` (30).
- `category_accuracy` is the fraction of labeled ids whose predicted category equals the label.
- `priority_agreement` is the fraction of labeled ids whose predicted priority equals the label.
- Unlabeled ids stay in `predictions` and stay out of both metrics.
- Report the measured fractions. The labels are the score.
- The runner reads `metrics` and `predictions`. The error analysis lives in the README.
- The runner overwrites `eval/results.json`. Generate it inside `make eval`.

## Runner

`meta.yaml` at the repo root. The runner executes these command strings literally:

```yaml
language: python
run_command: "make run"
eval_command: "make eval"
test_command: "make test"
```

The runner sets `LLM_BASE_URL`, `LLM_MODEL`, and `LLM_API_KEY`, then runs `eval_command` on a fresh clone. Boot succeeds in that environment. Any other setting has a default in code. When the variables are unset, default the base URL to `http://localhost:11434/v1`, the model to `llama3.2:3b`, and the API key to `ollama`. Keep the real key in `.env`.

The mechanical check fails when `eval_command` exits non-zero, `meta.yaml` is missing, `predictions` has fewer than 30 rows, or the run makes no model calls. Confirm it yourself: clone into an empty directory, set the three variables, run `make eval`, and see `eval/results.json` with 30 predictions.

## Dataset

Read these when implementing triage or eval:

- `dataset/tickets.json` — 30 inbound messages (`id`, `received_at`, `channel`, `from`, `subject`, `body`). Some are clear, some ambiguous, some adversarial or low-quality.
- `dataset/labels.json` — 16 ground-truth rows (`id`, `category`, `priority`) for the labeled subset. A few are debatable.
