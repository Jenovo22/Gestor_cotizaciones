# Telegram quote delivery

## Objective

Let the n8n AI Agent orchestrate discovery, exact quotation, and explicit Telegram quote delivery to the private chat the user initiates through the BoletoAI bot; purchases remain inactive for now.

## Problem and decision

The current quote-delivery implementation starts from a dashboard button; user now requires the n8n AI Agent to orchestrate catalog, quote, and send intent/status tools. The Bot API targets a `chat_id`, not a phone number. User chose **bot Start only**, then return to chat and say “ya inicié” so the Agent invokes verification; no phone/contact prompt. User also removed purchases from active scope; retain their code/data but hide/disable purchase paths.

## Scope and constraints

- The AI Agent uses the catalog and exact quote tools; PostgreSQL remains authoritative for prices. Connect narrowly scoped quote-delivery intent/status HTTP tools to the Agent so an explicit send request is orchestrated by the Agent, not a dashboard send button. Eliminate the duplicate post-Agent quote write path.
- The actual Telegram request remains in deterministic checkout after Start and Agent-triggered status/poll. The tool may accept a persisted `cotizacion_id`; checkout derives `session_id` from validated context, verifies ownership/expiry, and never accepts `chat_id`, phone or free-form message content from the model.
- Create a one-time, short-lived delivery intent bound to the persisted `cotizacion_id` and owning chat session. The quote and intent must remain unexpired at send time. Hash opaque deep-link tokens at rest.
- The user opens the private Telegram link and presses **Start**. Send only to the `chat_id` from that Start update; never accept a destination from the browser, infer it from a phone number, or send to a group/channel.
- After Start, send one plain-text summary built from database-persisted quote values: event, date/time, venue/city, locality, quantity, coupon if any, COP line-item breakdown, total, and expiry. State that it does not reserve seats and remains a synthetic demo quote.
- Mark an intent one-use and handle processing atomically. Definite failures may be retried only if safe; an uncertain Telegram response must not be automatically resent because Telegram may already have accepted it.
- No purchases/reservations are in active scope: hide the dashboard purchase form and disable active prepare/confirm purchase actions while preserving code and historical data. Do not expose purchase tools to the Agent.
- Do not collect phone numbers for quote delivery or pass arbitrary Telegram send capability to the AI Agent. The Agent may only call the constrained quote-intent/status tools. No Telegram calls in tests.
- Continue using the authenticated n8n checkout webhook and deterministic checkout API. Update `SPEC.md`, `PLAN.md`, `TASKS.md`, and `CONTEXTO_MAESTRO_BOLETOAI.md` before changing the checkout HTTP contract.

## Work units

- [x] TQD-01 — Add a quote-delivery intent model/migration and checkout actions that authorize one quote/session, expire with the quote, and bind to the user-started private chat.
- [x] TQD-02 — Add the opt-in dashboard action and n8n contract forwarding; after a valid Start, format the persisted quote as plain text and send via Telegram `sendMessage`.
- [x] TQD-03 — Add offline, isolated database and mocked Telegram regressions for quote ownership, session isolation, Start binding, phone-free behavior, expiry, replay/idempotency, message content, and definite/uncertain outcomes. Commit `39c64a2`.
- [x] TQD-04 — Connect the AI Agent to exact quote calculation and constrained quote-delivery intent/status tools; remove dashboard delivery initiation and the duplicate post-Agent quote writer. Update prompt/contract and credential merge to keep inputs safe. Implemented, parent-reviewed, and committed as `d82e21e`.
- [x] TQD-05 — Hide the purchase form and block active purchase prepare/confirm actions while retaining existing code, migrations and records. Verified and deployed locally on 2026-11-29.

## Acceptance criteria

- No message is sent merely because the quote was displayed; the user explicitly requests Telegram delivery, the Agent calls the one-time intent tool, and the user opens the bot link.
- The bot sends only after Start in a private chat. The recipient is that Telegram `chat_id`; the quote-delivery action does not request or use a phone number. After Start, the user returns to chat and the Agent calls the status tool to poll/send.
- The message uses the persisted quote’s event, locality, quantity, exact COP breakdown and expiry—not browser totals or model-generated monetary prose.
- Wrong session, wrong quote, expired quote/intent, replayed token, non-private chat, or unauthorized update cannot disclose a quote.
- Duplicate updates do not intentionally create duplicate sends. Uncertain Telegram outcomes are left uncertain and not blindly retried.
- No purchase, reservation, stock mutation, payment, phone prompt, or actual Telegram/provider call is introduced in tests. Agent tools expose only catalog, quote calculation, and constrained quote-delivery actions, never a purchase or arbitrary message/destination.

## Verification and progress

- Existing suite: `.venv/bin/python -m unittest discover -s tests -v`; isolated PostgreSQL harness: `bash scripts/db_test_isolated.sh`. New SQL behavior must have numbered transactional migration and test coverage.
- TQD-01–03 were committed as `39c64a2` and deployed as a dashboard-triggered quote send. TQD-04/05 replaced that interface/contract with Agent-owned orchestration and quote-only active scope; local deployment completed on 2026-11-29.
- Historical verification: 49 unittest cases (48 passed, 1 existing database integration test skipped); isolated PostgreSQL harness passed migration 008 and `tqd01_quote_delivery.sql`; workflow/syntax checks passed. No live Telegram/provider request or non-isolated database write was made.
- Mock all Telegram methods. No live Telegram send or quote delivery without a separate explicit authorization.
- TDD is not configured. Route is delegated direct implementation because TQD-04/05 cross chat UI/state, AI tool graph, n8n checkout contract, API, Telegram update polling, migrations and tests. Single writer, no parallel writers.
- Delivery strategy `ask-on-risk`; user selected chain strategy `stacked-to-main` only if PRs are later authorized. This cohesive cross-boundary work unit is 980 authored changed lines (569 additions, 411 deletions); keep tests/docs with the behavior rather than split dependent tool wiring into non-functional slices. No push/PR is authorized now. Current branch: `fix/chat-session-reviewable`.
- Engram mirror is pending session-registration recovery; this local task document is authoritative meanwhile.

## Deployment result and next step

- Deployment: all migrations were already applied. Rebuilt and recreated app/checkout containers; imported and published the chat workflow and quote-only checkout contract; restarted n8n. PostgreSQL readback reports both workflows active, and exported workflow readback confirmed the four expected `BoletoAI Webhook Header` bindings. App and n8n health endpoints returned `ok`; Compose reports app healthy and checkout/n8n running. Telegram token and bot username are configured (values not displayed). No live model/provider call or Telegram message was sent; user-driven end-to-end behavior remains for personal testing at `http://localhost:8501`.
- Verification before deployment: `.venv/bin/python -m unittest discover -s tests -v` — 56 tests, 55 passed and 1 existing PostgreSQL-dependent purchase test skipped; `bash scripts/db_test_isolated.sh` — passed; `node tests/test_workflow_agent_orchestration.js`, Node/shell syntax and `git diff --check` — passed. TQD-04/05 implementation is committed locally as `d82e21e`; model tool selection was not externally live-tested.
- Parent verification found two polling hazards and corrected them: terminal/expired intents no longer poll, and quote-only polling ignores legacy purchase `/start` and contact handling. The shared Telegram `getUpdates` cursor remains global, so polling can consume and ignore unrelated bot updates; coordinate any future parallel bot-update consumer or use a separate bot. Final independent review found no blockers. Full suite: 56 tests, 55 passed and 1 PostgreSQL-dependent purchase test skipped; isolated database harness and focused workflow/syntax checks passed. Agent tool selection and delivery were not tested against live services.
- Runtime failure after deployment: the user saw the generic n8n query error. Recent n8n logs reported `Node does not have a supplyData method defined`; inspection of the installed v2.32.5 packages confirmed regular `HttpRequestV3` only has `execute`, while `ToolHttpRequest` implements `supplyData`. Replaced both Agent-connected delivery nodes with `@n8n/n8n-nodes-langchain.toolHttpRequest` (typeVersion 1.1), keeping the action and session fixed and exposing only a typed `cotizacion_id` placeholder. Committed as `bd68511` and reimported/published/restarted n8n. Runtime readback confirms both tools, placeholders, credential bindings, and active workflow; installed node class provides `supplyData`.
- Post-fix checks: full unittest suite — 56 tests, 55 passed and 1 PostgreSQL-dependent test skipped; workflow contract tests — 14 passed; Agent orchestration test, Node/shell syntax and JSON/diff checks passed. App and n8n health endpoints returned `ok`. No live model/provider invocation or Telegram message was made; user should retry personally at `http://localhost:8501`.
- Follow-up logs showed Tool HTTP Request v1.1 had `supplyData` but no `execute`; the Agent's core execution path rejected those nodes, and changing all tool edges to index 0 alone did not fix it. The next attempt with regular HTTP Request v4.2 then logged `Node does not have a supplyData method defined`. No quote-delivery intent appeared in either failed interval, so neither request reached checkout. The installed Tool HTTP Request implementation uses `N8nTool` for typeVersion >= 1.1 and legacy `DynamicTool` below that. Final correction uses Tool HTTP Request typeVersion 1, which returns `DynamicTool` and runs its configured HTTP helper directly; it keeps action/session fixed and exposes only a typed `cotizacion_id` placeholder. All four tool edges stay on Agent Tool index 0. Committed as `4a51da9`, reimported/published/restarted n8n; runtime export confirms v1 nodes, one ID placeholder, preserved credentials, all tool indices 0, and active workflow. App/n8n health checks pass. No live provider call or Telegram send was performed; user should retry link creation.

Deployment was explicitly authorized by the user. No live Telegram send was made during deployment; the user intends to test the running app personally.
