# Chat quotation session

## Objective

Ensure each signed dashboard chat turn is bound to an owned PostgreSQL chat session before it reaches n8n, and make quote requests reliably calculate and display exact persisted quotes without reserving stock or creating purchases.

## Problem and rationale

The dashboard originally sent an unregistered conversation UUID, so catalog lookup worked but exact quotations failed. The signed gateway now registers/refreshes the session before forwarding sanitized chat fields. Live deployment is healthy, but two authorized synthetic requests asked for a quote and reached n8n successfully while the agent called only the catalog tool. The deployed workflow still treats both tools as optional AI-agent tools and formats success without a quote; the repository template now has a deterministic quote path pending local deployment.

## Scope and constraints

- Verify and consume each signed turn at checkout; forward only `session_id`, `mensaje`, and `accion` to n8n.
- The user chose: calculate a quote whenever event, locality, and quantity are available, including during exploration/comparison; ask for missing fields when insufficient.
- Disambiguation rule: quote only when one event and one locality are uniquely identified; if multiple catalog matches remain, ask which one instead of selecting on the user's behalf.
- Deterministic readiness rule: event and locality must each be explicitly present in the user's message and match exactly one catalog result after case/diacritic-insensitive normalization; quantity must be explicitly stated as one supported integer from 1–6. Missing, partial, or multiple matches are not ready and require clarification.
- Implementation direction: use a deterministic workflow branch and the existing parameterized PostgreSQL quote function, not an optional LLM tool call. The deployed workflow's existing `BoletoAI PostgreSQL Tools` credential is a PostgreSQL credential shared by its catalog/quote nodes; extend the merge helper to transfer that existing binding to the new deterministic Postgres node without storing credential IDs/secrets in the template.
- The user permits separate agentic flows for functions such as payment or quotation if needed to avoid conflicts. Current design keeps quotation deterministic and checkout/purchase in its separate existing flow; no second agent is needed for this bounded quote fix.
- Keep calculation in the existing parameterized PostgreSQL quote function. Never let the LLM perform COP arithmetic.
- Do not create a reservation, modify stock, send Telegram, or make a payment for a quote.
- Do not contact model providers again without explicit user authorization. No remote/push is authorized.
- No project TDD mode has been established; Python unit runner is `.venv/bin/python -m unittest discover -s tests -v`.
- Delivery strategy: `ask-on-risk`; current fix forecast is below the advisory 400 authored-line heuristic, no chain strategy selected.

## Work units

- [x] CQS-01 — Add signed one-use chat-turn ingress, register/refresh session before n8n, preserve the proof-free workflow contract, and deploy locally. Evidence: commits `44d4969` (DB) and `68483a7` (gateway/workflow); migration 006 applied; isolated DB suite passed exact 250272 COP quote behavior, nonce replay/stale rejection, no stock decrement, and unchanged existing quote expiry. Unit suite: 14 tests, 13 passed, 1 skipped because it requires the live local PostgreSQL checkout fixture. App and n8n health endpoints returned `ok`; workflow is active. Live quote test is not part of this completed ingress unit.
- [x] CQS-02 — Enforce the selected quote-readiness behavior (one explicit event/locality exact match plus explicit quantity causes quote invocation; multiple/missing matches ask for clarification) and cover it with focused workflow tests. Commit `d9a485d`; workflow imported/published locally and n8n restarted. Parent confirmed it is active, the two deterministic Postgres nodes have the existing credential binding, and app/n8n health endpoints return `ok`. The quote flow is deployed, but no new live provider request was made; end-to-end model verification remains pending explicit authorization.

## Acceptance criteria

- First signed turn provisions an owned session; its owner can refresh; mismatched ownership stops before the agent.
- n8n never receives the nonce, attestation, timestamp, or reusable per-session proof.
- When one explicitly named event, one explicitly named locality, and an explicit supported quantity (1–6) are uniquely identified, the workflow invokes the exact persisted quote function even during exploration/comparison; matching is case/diacritic-insensitive but not fuzzy. If data is missing, partial, or multiple matches remain, it asks for clarification without inventing or choosing values.
- A quote response includes verified event/locality/quantity and exact database amounts; it does not reserve stock, create a purchase, or send Telegram.
- A quote-ready response cannot be reported as successful with no quote-tool evidence.
- Workflow template remains free of provider credentials and checkout behavior remains separate.

## Verification and progress

- `.venv/bin/python -m unittest discover -s tests -v`: 14 discovered, 13 passed, 1 skipped (`requires local migrated PostgreSQL`).
- `bash scripts/db_test_isolated.sh`: passed; exact reference fixture was 250272 COP and stock/quote-expiry invariants held.
- `docker compose config --quiet`: passed; local app and n8n health endpoints returned `ok`; migration 006 is recorded and the chat workflow is active.
- Two authorized live synthetic requests returned HTTP 200 and matching session IDs but only invoked `consultar_catalogo_eventos`; no quote was returned. Do not claim end-to-end quote success. Further provider testing requires fresh explicit consent.
- Current branch: `fix/chat-session-reviewable`; latest work-unit commit `d9a485d`. No push or PR.
- Engram mirror is pending: `mem_save` could not confirm session registration; the local document is authoritative until synchronization succeeds.
- CQS-02 implementation uses deterministic post-agent catalog validation and parameterized quote nodes, runtime credential handoff in the merge helper, and offline fixtures/tests. Scoped review correction filters locality candidates to the uniquely matched event; the fixture verifies that the same locality label on an unrelated event is not ambiguous, while repeated event names across event IDs still clarify.
- Local checks: `.venv/bin/python -m unittest discover -s tests -v` passed (15 tests, 1 existing PostgreSQL-gated skip); `node tests/test_workflow_quote_fallback.js`, Node syntax, workflow JSON/Code-node syntax, and `git diff --check` passed. `bash scripts/db_test_isolated.sh` passed the CQS-01 isolation/reference-quote invariants. No live provider request was made for CQS-02.
- Independent verification found a 50-row cap in the deterministic catalog lookup. The active local catalog currently returns 22 rows, so all current synthetic entries are inside the bound; if the catalog grows beyond 50, the flow conservatively asks rather than guessing. This limit is documented in `n8n/README.md`.
- Parent risk assessment: `high` (`process_boundary` in the workflow contract test); RDD remains clone-local off. Writer checks and independent read-only verification completed. No live provider test was run for CQS-02.
- Deployment completed locally with `bash scripts/n8n_import.sh --update`, publishing workflow `b0a00000-0000-4000-8000-000000000014`, and restarting n8n. Database readback confirmed active=true and `BoletoAI PostgreSQL Tools` assigned to both deterministic Postgres nodes; Streamlit and n8n health endpoints returned `ok`. No live model request or provider behavior was verified.

## Next step

Ask for fresh explicit authorization before any live model-provider test; the local dashboard is available at `http://localhost:8501`.
