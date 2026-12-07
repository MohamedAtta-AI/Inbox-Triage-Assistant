# Inbox triage

Inbox Triage makes a first-pass classification and an editable reply draft for each support message. A human reviews every draft. The app records approval or rejection, but it never sends a reply.

![How one support message is triaged: three callers (review desk, JSON API, eval runner) share triage(ticket, complete). Inside it, guards run first, then the model, a schema gate, one repair retry and a safe fallback. Guarded and fallback results escalate, and a person makes every decision.](docs/inbox-triage-flow.svg)

Read the diagram top to bottom. Every caller goes through the same function, and every path out of it returns a schema-valid triage, so no caller handles model failures itself. Red marks paths that skip or abandon the model and escalate to a person. Green marks a validated model answer. [`docs/inbox-triage-flow.html`](docs/inbox-triage-flow.html) wraps the same SVG for presenting full-screen.

## Install

Requirements: `make`, [uv](https://docs.astral.sh/uv/), and an OpenAI-compatible model endpoint (the defaults target a local [Ollama](https://ollama.com) with `llama3.2:3b` pulled). If `uv` isn't installed, the Makefile installs it into `.tools/` on first use (pip in a venv, else uv's official installer), and uv downloads Python 3.12 if the machine has an older Python. From the repository root:

```sh
uv sync --all-groups
ollama pull llama3.2:3b      # only if you use the default local model
cp .env.example .env         # optional; edit to point at another endpoint
```

`uv run` (used by every Makefile target) also syncs on first use, so `uv sync` is optional.

## Environment

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLM_BASE_URL` | `http://localhost:11434/v1` | OpenAI-compatible API base URL |
| `LLM_MODEL` | `llama3.2:3b` | Model name served by that endpoint |
| `LLM_API_KEY` | `ollama` | API key; local Ollama accepts this placeholder |

Values can be exported in the process environment or placed in `.env`; real environment variables win over `.env`. Any unset or empty value uses its default. Keep a real key in `.env`, which Git ignores. Two optional settings have defaults in code: `LLM_TIMEOUT` (seconds per request, default `180`) and `LLM_MAX_RETRIES` (default `3`; the SDK retries connection errors, timeouts, 429 and 5xx with backoff). If an endpoint rejects JSON mode (`response_format`), the request is sent again without it.

## Run

```sh
make run
```

Open <http://127.0.0.1:8000>. The review desk has two panes, like a mail client:

- **Message list** (left): all 30 tickets from `dataset/tickets.json`, filterable by *To review*, *Approved*, *Rejected* and *All*. Each row shows the triage priority, category and an *Escalated* flag once a ticket has been triaged, plus the reviewer's decision.
- **Message** (right): the original message, the triage as a slip whose colour follows priority (category, priority, summary, confidence meter, and a "Needs a person first" notice when `escalate` is true), and the editable reply draft.

Reviewer actions:

| Action | What it does |
| --- | --- |
| Open a ticket | Triage runs on first open and is cached in `data/triage.json`. |
| **Triage all messages** (queue page) | Triage every uncached ticket in a background thread. The queue page refreshes itself to show progress. Useful because a small local model can take up to a minute per ticket. |
| **Save draft** | Store the edited reply in `data/reviews.json` with status `draft`, no decision. |
| **Approve** / **Reject** | Store the decision and the current reply text in `data/reviews.json`, then offer a link to the next undecided ticket. |
| **Run triage again** | Drop this ticket's cached triage and call the model again. |

Nothing is ever transmitted. An approved reply is saved for someone to send from the real help desk. If the model is unreachable, the ticket page says so and offers a retry instead of failing. Both `data/` files are local runtime data and are ignored by Git.

### HTTP routes

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/triage` | JSON: one ticket object (same shape as `dataset/tickets.json`) in, one triage object out |
| `GET` | `/?view=review\|approved\|rejected\|all` | Review queue |
| `GET` | `/tickets/{id}` | Ticket detail and triage |
| `POST` | `/tickets/{id}/edit` | Save edited reply as a draft |
| `POST` | `/tickets/{id}/decision` | `status=approved\|rejected` plus `suggested_reply` |
| `POST` | `/tickets/{id}/retriage` | Clear cached triage for one ticket |
| `POST` | `/triage-all` | Start background triage of uncached tickets |

```sh
curl -s localhost:8000/api/triage -H 'content-type: application/json' \
  -d '{"id":"T-001","received_at":"2026-06-22T08:14:00Z","channel":"email","from":"a@example.com","subject":"Charged twice","body":"I was charged twice for June."}'
```

## Eval

```sh
make eval
```

This calls the shared `triage` function for all 30 tickets and overwrites **`eval/results.json`**: `metrics.category_accuracy`, `metrics.priority_agreement`, and 30 `predictions`. Metrics use only the 16 labeled ids in `dataset/labels.json`; unlabeled ids stay in `predictions` only. Empty, unreadable and instruction-override messages are answered by guards before the model (3 of 30: T-004 keyboard mash, T-008 prompt injection, T-030 empty body), and their predictions count in the metrics. The other 27 tickets each make at least one model call. A full run took about 5 minutes (276 s) with `llama3.2:3b` on a laptop CPU. If one ticket's model call still fails after retries, that ticket gets an escalated fallback prediction and the run continues; the summary line counts model calls, failed calls and fallbacks. If no model call succeeds at all, `make eval` exits non-zero and writes nothing rather than guessed results.

## Test

```sh
make test
```

The offline suite covers the guards, the schema gate, the one repair retry, the fallback, the API and review actions, model outages, the store, eval scoring, and the README contract. Every test passes a fake `complete`; none contacts Ollama.

## Error analysis

Measured with local `llama3.2:3b` (temperature 0) from a fresh copy of the repo on 2026-12-07: category accuracy **0.8125 (13/16)** and priority agreement **0.625 (10/16)**. All 30 tickets produced predictions. The first prompt scored 0.50 and 0.5625; adding explicit category boundaries and a priority rubric fixed five category labels and one priority label.

Three category misses remain:

- **T-013** "how do I add a teammate" was labeled feature request (truth: account). The model reads a how-to question as asking for a capability.
- **T-017** "Cancel my subscription" was labeled account (truth: billing). Cancellation sits on the account/billing boundary even though the prompt names it as billing.
- **T-019** "Webhook signature mismatch" was labeled security (truth: bug). The words *signing secret* pull a 3B model toward security, despite the prompt's counterexample.

Six priority misses remain, and they lean one way: the model is pulled toward **medium**.

- Raised low to medium: a no-rush feature ask (T-003), an invoice request (T-009), and the teammate how-to (T-013). The model ignores explicit "no rush" wording.
- Lowered high to medium: the duplicate charge (T-001), which has direct financial impact.
- Off by one in other directions: cancellation (T-017) came out high, not medium. The production webhook failure (T-019) came out high, not urgent.

Some labels are debatable (the dataset says so), but the pattern is clear. **Next change:** add 4–6 short few-shot examples covering exactly these boundaries (how-to vs feature, cancellation as billing, integration failure vs security, "no rush" as low, a duplicate charge as high). Then re-measure, and try a larger model to see how much of the gap is model size.

## Decisions

- **One deep function.** `triage(ticket, complete) -> Triage` owns the guards, prompt, schema gate, one repair retry, and safe fallback. The API, the review pages, the bulk triage worker and `eval/run.py` all call it. `complete` is injected, so tests use fakes.
- **Schema first.** Pydantic enums constrain category and priority, and extra fields are rejected. The ticket id always comes from the source ticket, never the model. `escalate` is computed, not trusted: true for security, for confidence under 0.6, and for every guard result.
- **Guards before the model.** Empty, gibberish and instruction-override bodies never reach the model, so a prompt injection cannot steer the output. The phrase list is narrow, so ordinary password-reset or webhook-secret tickets go to the model.
- **Server-rendered UI, not a React/shadcn app.** The brief asks for one process serving server-rendered forms and one CSS file. A component-library frontend would add a Node build, a second process and an API client for a four-action workflow. The redesign instead borrows the familiar inbox layout (list plus reading pane) and keeps the page plain HTML. Every action is a real form post, so it works without JavaScript and needs no build step. The only bold visual element is the triage slip, so priority and escalation stand out.
- **Lazy triage plus an opt-in bulk run.** The queue never calls the model, so it loads instantly and costs nothing. Triage happens on open, or for every ticket when the reviewer chooses *Triage all messages*.
- **JSON files for storage.** They keep the example small and easy to inspect. Writes go through one process-wide lock because the bulk worker and request threads share the files.

## Trade-offs

- Lazy triage means the first open of a ticket can block for the length of one model call. The bulk button and the cache hide this, but there is no streaming or spinner, because there is no JavaScript.
- Editing a reply after approving it moves the ticket back to *draft*. The approved text must be what was approved, at the cost of one extra click.
- Computing `escalate` from category and confidence is predictable, but it depends on the model's self-reported confidence, which small models calibrate poorly.
- Eval prefers finishing over stopping. A ticket whose model call fails after retries is scored as an escalated fallback (other/low), which lowers the metrics rather than hiding the failure. The printed summary shows how many fallbacks there were.
- Bulk triage runs in an in-process thread. That is simple and fits one process, but a restart drops progress (cached results are kept) and there is no job queue.

## Limitations

- No authentication, no multi-user support, no audit trail beyond the latest decision and `updated_at` per ticket. Run it on a trusted machine or network only.
- JSON storage is not safe across multiple processes; run a single uvicorn worker.
- The injection guard is a phrase list. Subtle or non-English injection attempts reach the model; the system prompt tells it to ignore them, and anything classed as security escalates, but the guard is not a complete defence.
- Gibberish detection is a heuristic: fewer than three distinct readable words, where keyboard mash (a run of four consonants) and filler such as "test" don't count. A short real message such as "doesnt work anymore, please fix asap" still reaches the model, which is intended.
- Accuracy is measured on 16 labeled tickets, so one ticket moves a metric by about 6 points.

## Verify like the runner

```sh
git clone <repo> /tmp/inbox-triage && cd /tmp/inbox-triage
export LLM_BASE_URL=http://localhost:11434/v1 LLM_MODEL=llama3.2:3b LLM_API_KEY=ollama
make eval   # writes eval/results.json with 30 predictions and both metrics
make test
make run
```

`meta.yaml` names the same three commands for the runner.
