# Telegram quote delivery

## Objective

Let a user explicitly request a persisted chat quote be sent as a text message to the private Telegram chat that they initiate through the BoletoAI bot.

## Problem and decision

Quotes are currently displayed in the dashboard, but there is no action to send them through Telegram. The Bot API targets a `chat_id`, not a phone number. The user chose **bot Start only**: do not ask for a phone number or contact share. The private chat opened through the one-time quote link is the recipient.

## Scope and constraints

- Add an opt-in **Enviar cotización por Telegram** action associated with a displayed, persisted quote. A user’s chat request to send it should direct them to this action; the AI Agent must not send or otherwise mutate data.
- Create a one-time, short-lived delivery intent bound to the persisted `cotizacion_id` and owning chat session. The quote and intent must remain unexpired at send time. Hash opaque deep-link tokens at rest.
- The user opens the private Telegram link and presses **Start**. Send only to the `chat_id` from that Start update; never accept a destination from the browser, infer it from a phone number, or send to a group/channel.
- After Start, send one plain-text summary built from database-persisted quote values: event, date/time, venue/city, locality, quantity, coupon if any, COP line-item breakdown, total, and expiry. State that it does not reserve seats and remains a synthetic demo quote.
- Mark an intent one-use and handle processing atomically. Definite failures may be retried only if safe; an uncertain Telegram response must not be automatically resent because Telegram may already have accepted it.
- Do not create purchases/reservations, reserve inventory, collect phone numbers for quote delivery, pass Telegram send capability to the AI Agent, or call Telegram in tests. The separate demo-purchase flow continues to verify its own phone/contact.
- Continue using the authenticated n8n checkout webhook and deterministic checkout API. Update `SPEC.md`, `PLAN.md`, `TASKS.md`, and `CONTEXTO_MAESTRO_BOLETOAI.md` before changing the checkout HTTP contract.

## Work units

- [x] TQD-01 — Add a quote-delivery intent model/migration and checkout actions that authorize one quote/session, expire with the quote, and bind to the user-started private chat.
- [x] TQD-02 — Add the opt-in dashboard action and n8n contract forwarding; after a valid Start, format the persisted quote as plain text and send via Telegram `sendMessage`.
- [x] TQD-03 — Add offline, isolated database and mocked Telegram regressions for quote ownership, session isolation, Start binding, phone-free behavior, expiry, replay/idempotency, message content, and definite/uncertain outcomes. Commit `39c64a2`.

## Acceptance criteria

- No message is sent merely because the model or dashboard displayed a quote; the user explicitly requests Telegram delivery and opens the one-time bot link.
- The bot sends only after Start in a private chat. The recipient is that Telegram `chat_id`; the quote-delivery action does not request or use a phone number. Existing phone verification for demo purchases remains separate.
- The message uses the persisted quote’s event, locality, quantity, exact COP breakdown and expiry—not browser totals or model-generated monetary prose.
- Wrong session, wrong quote, expired quote/intent, replayed token, non-private chat, or unauthorized update cannot disclose a quote.
- Duplicate updates do not intentionally create duplicate sends. Uncertain Telegram outcomes are left uncertain and not blindly retried.
- No reservation, stock mutation, payment, personal phone collection, AI send tool, or actual Telegram/provider call is introduced in tests.

## Verification and progress

- Existing suite: `.venv/bin/python -m unittest discover -s tests -v`; isolated PostgreSQL harness: `bash scripts/db_test_isolated.sh`. New SQL behavior must have numbered transactional migration and test coverage.
- TQD-01–03 are committed as `39c64a2` and parent-tested/independently reviewed with no blockers. Migration 008 was applied and the checkout workflow was reimported/published locally; it is active with its credential binding preserved. Full unittest suite ran 49 tests: 48 passed, 1 existing database integration test skipped. Isolated PostgreSQL harness passed all migrations and SQL tests including `tqd01_quote_delivery.sql`; checkout JSON/Code-node JavaScript, shell syntax and `git diff --check` passed. No live Telegram/provider request or non-isolated database write was made.
- Mock all Telegram methods. No live Telegram send or quote delivery without a separate explicit authorization.
- TDD is not configured. Route is delegated direct implementation because work crosses chat UI/state, n8n checkout contract, API, Telegram update polling, migration and tests. Single writer, no parallel writers.
- Delivery strategy `ask-on-risk`; current staged work unit is 468 authored changed lines (advisory, not a cap). User selected chain strategy `stacked-to-main` if PRs are later authorized; no push/PR is authorized now. Current branch: `fix/chat-session-reviewable`.
- Engram mirror is pending session-registration recovery; this local task document is authoritative meanwhile.

## Next step

Quote-delivery workflow is deployed locally and healthy. Do not send a live quote until the user explicitly requests a test; dashboard: `http://localhost:8501`.
