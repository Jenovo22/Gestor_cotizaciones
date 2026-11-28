# Chat quotation session

## Objective

Ensure signed dashboard chat turns are bound to owned PostgreSQL sessions, allow open-ended discovery of available events, and calculate exact persisted quotes when the user provides sufficient unique details—without reserving stock or creating purchases.

## Problem and rationale

The dashboard originally sent an unregistered conversation UUID, so catalog lookup worked but exact quotations failed. The signed gateway now registers/refreshes the session before forwarding sanitized chat fields. CQS-02 added a deterministic quote branch and passed a live exact quote. The user then reported a regression: asking which events are available is sent into the quote-readiness clarification and demands an exact event name before showing catalog results.

## Scope and constraints

- Verify and consume each signed turn at checkout; forward only `session_id`, `mensaje`, and `accion` to n8n.
- The user chose: calculate a quote whenever event, locality, and quantity are available, including during exploration/comparison; ask for missing fields when insufficient.
- Open-ended event discovery must not require a specific event name or be replaced with quote-only clarification. Preserve the agent's catalog answer when no deterministic quote is ready; quote-request clarification remains for the quote conversation.
- Disambiguation rule: quote only when one event and one locality are uniquely identified; if multiple catalog matches remain, ask which one instead of selecting on the user's behalf.
- Deterministic readiness rule: event and locality must each be explicitly present in the user's message and match exactly one catalog result after case/diacritic-insensitive normalization; quantity must be explicitly stated as one supported integer from 1–6. A unique event may match its base name with a descriptive parenthetical suffix (such as `(DEMO)`) omitted; if multiple events share that base, ask which one. Missing or multiple matches are not ready and require clarification.
- Implementation direction: use a deterministic workflow branch and the existing parameterized PostgreSQL quote function, not an optional LLM tool call. The deployed workflow's existing `BoletoAI PostgreSQL Tools` credential is a PostgreSQL credential shared by its catalog/quote nodes; extend the merge helper to transfer that existing binding to the new deterministic Postgres node without storing credential IDs/secrets in the template.
- The user permits separate agentic flows for functions such as payment or quotation if needed to avoid conflicts. Current design keeps quotation deterministic and checkout/purchase in its separate existing flow; no second agent is needed for this bounded quote fix.
- Keep calculation in the existing parameterized PostgreSQL quote function. Never let the LLM perform COP arithmetic.
- Do not create a reservation, modify stock, send Telegram, or make a payment for a quote.
- Do not contact model providers again without explicit user authorization. No remote/push is authorized.
- No project TDD mode has been established; Python unit runner is `.venv/bin/python -m unittest discover -s tests -v`.
- Delivery strategy: `ask-on-risk`; current fix forecast is below the advisory 400 authored-line heuristic, no chain strategy selected.

## Work units

- [x] CQS-01 — Add signed one-use chat-turn ingress, register/refresh session before n8n, preserve the proof-free workflow contract, and deploy locally. Evidence: commits `44d4969` (DB) and `68483a7` (gateway/workflow); migration 006 applied; isolated DB suite passed exact 250272 COP quote behavior, nonce replay/stale rejection, no stock decrement, and unchanged existing quote expiry. Unit suite: 14 tests, 13 passed, 1 skipped because it requires the live local PostgreSQL checkout fixture. App and n8n health endpoints returned `ok`; workflow is active. Live quote test is not part of this completed ingress unit.
- [x] CQS-02 — Enforce the selected quote-readiness behavior (one explicit event/locality exact match plus explicit quantity causes quote invocation; a unique base name may omit a descriptive suffix such as `(DEMO)`; multiple/missing matches ask for clarification) and cover it with focused workflow tests. Commits `d9a485d` and `5e034b2`; workflow imported/published, n8n restarted, active status and both existing PostgreSQL credential bindings verified. No further provider call was made after the alias update.
- [x] CQS-03 — After fresh user authorization, run one synthetic end-to-end quote through the updated dashboard/gateway/n8n and verify event, locality, quantity, total, and no reservation.
- [x] CQS-04 — Restore open-ended event discovery. When quote readiness is false, the workflow routes to the response formatter and preserves the agent's answer/catalog evidence; deterministic quote behavior is unchanged. Prompt distinguishes discovery from quote requests. Offline regressions cover open and filtered discovery, no quote, agent clarification preservation, false-branch routing, and prompt parity. Commit `7731c7e`; workflow redeployed, active state/credential bindings and app/n8n health verified. No provider call was made after this fix.

## Acceptance criteria

- First signed turn provisions an owned session; its owner can refresh; mismatched ownership stops before the agent.
- n8n never receives the nonce, attestation, timestamp, or reusable per-session proof.
- When one explicitly named event (including a unique base name with an omitted descriptive parenthetical suffix), one explicitly named locality, and an explicit supported quantity (1–6) are uniquely identified, the workflow invokes the exact persisted quote function even during exploration/comparison; matching is case/diacritic-insensitive, exact, and not fuzzy. If data is missing or multiple matches remain, it asks for clarification without inventing or choosing values.
- A general request such as “¿Qué eventos hay disponibles?” can return catalog results without an event name; a non-ready quote branch must not overwrite discovery output with a blanket quote clarification.
- A quote response includes verified event/locality/quantity and exact database amounts; it does not reserve stock, create a purchase, or send Telegram.
- A quote-ready response cannot be reported as successful with no quote-tool evidence.
- Workflow template remains free of provider credentials and checkout behavior remains separate.

## Verification and progress

- `.venv/bin/python -m unittest discover -s tests -v`: 14 discovered, 13 passed, 1 skipped (`requires local migrated PostgreSQL`).
- `bash scripts/db_test_isolated.sh`: passed; exact reference fixture was 250272 COP and stock/quote-expiry invariants held.
- `docker compose config --quiet`: passed; local app and n8n health endpoints returned `ok`; migration 006 is recorded and the chat workflow is active.
- Two authorized requests to the original workflow returned HTTP 200 and matching session IDs but only invoked `consultar_catalogo_eventos`; no quote was returned. A later authorized request to the initial deterministic workflow also returned HTTP 200 but lacked a quote because the title suffix was omitted. CQS-03 passed after the unique-base alias was redeployed.
- Current branch: `fix/chat-session-reviewable`; CQS-04 commit `7731c7e`. No push or PR.
- Engram mirror is pending: `mem_save` could not confirm session registration; the local document is authoritative until synchronization succeeds.
- CQS-02 implementation uses deterministic post-agent catalog validation and parameterized quote nodes, runtime credential handoff in the merge helper, and offline fixtures/tests. Scoped review correction filters locality candidates to the uniquely matched event; the fixture verifies that the same locality label on an unrelated event is not ambiguous, while repeated event names across event IDs still clarify.
- Local checks: `.venv/bin/python -m unittest discover -s tests -v` passed (15 tests, 1 existing PostgreSQL-gated skip); `node tests/test_workflow_quote_fallback.js`, Node syntax, workflow JSON/Code-node syntax, and `git diff --check` passed. `bash scripts/db_test_isolated.sh` passed the CQS-01 isolation/reference-quote invariants. One CQS-02 provider request was made after fresh authorization; it returned HTTP 200 but no quote because the `(DEMO)` suffix was omitted.
- Independent verification found a 50-row cap in the deterministic catalog lookup. The active local catalog currently returns 22 rows, so all current synthetic entries are inside the bound; if the catalog grows beyond 50, the flow conservatively asks rather than guessing. This limit is documented in `n8n/README.md`.
- Parent risk assessment: `high` (`process_boundary` in the workflow contract test); RDD remains clone-local off. Writer checks and independent read-only verification completed.
- Deployment completed locally with `bash scripts/n8n_import.sh --update`, publishing workflow `b0a00000-0000-4000-8000-000000000014`, and restarting n8n. Database readback after the alias correction confirmed active=true and `BoletoAI PostgreSQL Tools` assigned to both deterministic Postgres nodes; Streamlit and n8n health endpoints returned `ok`.
- After deployment, one authorized live request returned HTTP 200 with a matching session but no quote; local catalog readback showed the unique title is `Risas a 2.150 Metros (DEMO)`, while the message omitted `(DEMO)`. The user approved treating a unique base name as a match, with clarification if multiple events share that base. No reservation, payment, or Telegram action occurred.
- Alias-correction checks: `node tests/test_workflow_quote_fallback.js` passed; `.venv/bin/python -m unittest discover -s tests -v` passed (15 tests, 1 existing PostgreSQL-gated skip); workflow JSON/Code-node syntax and `git diff --check` passed. The alias correction was deployed; active status, credential bindings, and app/n8n health were rechecked. No provider call was made after the alias fix.
- CQS-03 live test, after explicit authorization: one request returned HTTP 200/status `ok`, matching session, both catalog and quote tools, event `Risas a 2.150 Metros (DEMO)`, locality `General`, quantity 2, total `79996 COP`, and `reserva_confirmada: null`. No automatic retry, payment, Telegram action, or reservation was performed.
- CQS-04 checks passed after synchronizing the embedded prompt: the quote fallback Node test and 15-test Python suite passed (1 existing PostgreSQL-gated skip), along with workflow JSON/prompt parity and `git diff --check`. Independent review found no blockers. No provider, database, reservation, Telegram, payment, or remote call was made for this work.
- CQS-04 deployment: imported/published workflow `b0a00000-0000-4000-8000-000000000014` and restarted n8n. Readback confirmed active=true and the existing Postgres credential on both deterministic nodes; app and n8n health endpoints returned `ok`. No live model-provider test was run after this fix.

## Next step

The discovery fix is complete and deployed. No post-fix provider request was made; dashboard: `http://localhost:8501`.
