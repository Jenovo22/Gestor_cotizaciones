# Telegram quote delivery

## Objective

Let the n8n AI Agent orchestrate discovery, exact quotation, and confirmed delivery of a synthetic quote PDF to the project's fixed Telegram demo chat. Purchases and payments remain inactive.

## Problem and decision

The previously deployed flow used temporary bot links and a `/start` polling step. User now requires one fixed chat ID from `.env`, the existing BotFather token, no phone linking or temporary links, and an agent conversation that requests the customer's full name followed by explicit send confirmation. Checkout renders and sends a PDF with synthetic unique QR codes; Streamlit reports only the actual Bot API outcome. User's E2E test is explicitly authorized and uses a fictitious customer; no purchase/payment is involved.

## Scope and constraints

- PostgreSQL remains authoritative for quote values. The Agent calls one narrowly scoped PDF delivery tool; the action and confirmation check are fixed in the workflow, and the model cannot supply destination, chat ID, phone, amount or QR codes.
- Checkout derives `session_id` from validated context, verifies quote ownership/expiry, validates the full name and current-turn confirmation, reads `TELEGRAM_CHAT_ID` from its environment, and persists a one-send attempt before network I/O.
- The PDF contains the fictional name, event/date/locality, quantity, total, one globally unique demo code and QR per quoted entry, and a prominent no-payment/no-valid-entry disclaimer.
- Persist the real send outcome and `message_id`; definitive rejection is `FAILED`, ambiguous response is `UNCERTAIN` and is never automatically resent. A retry is allowed only after definitive failure and new explicit confirmation.
- Streamlit shows success only with an actual Telegram `message_id`; it displays a truthful failed/uncertain state otherwise.
- No purchases/reservations are in active scope: hide the dashboard purchase form and disable active prepare/confirm purchase actions while preserving code and historical data. Do not expose purchase tools to the Agent.
- Do not collect phone numbers or create/poll temporary Telegram links in the active quote flow. Keep purchases/reservations disabled and preserve historical code/data.
- Never print or copy the BotFather token. Unit/integration tests use mocks; only the explicitly authorized live test sends a connection check and fictitious demo PDF to the configured chat.
- Continue using the authenticated n8n checkout webhook and deterministic checkout API. Update `SPEC.md`, `PLAN.md`, `TASKS.md`, and `CONTEXTO_MAESTRO_BOLETOAI.md` before changing the checkout HTTP contract.

## Work units

- [x] TQD-01 — Add a quote-delivery intent model/migration and checkout actions that authorize one quote/session, expire with the quote, and bind to the user-started private chat.
- [x] TQD-02 — Add the opt-in dashboard action and n8n contract forwarding; after a valid Start, format the persisted quote as plain text and send via Telegram `sendMessage`.
- [x] TQD-03 — Add offline, isolated database and mocked Telegram regressions for quote ownership, session isolation, Start binding, phone-free behavior, expiry, replay/idempotency, message content, and definite/uncertain outcomes. Commit `39c64a2`.
- [x] TQD-04 — Connect the AI Agent to exact quote calculation and constrained quote-delivery intent/status tools; remove dashboard delivery initiation and the duplicate post-Agent quote writer. Update prompt/contract and credential merge to keep inputs safe. Implemented, parent-reviewed, and committed as `d82e21e`.
- [x] TQD-05 — Hide the purchase form and block active purchase prepare/confirm actions while retaining existing code, migrations and records. Verified and deployed locally on 2026-11-29.
- [x] TQD-06 — Replace temporary links with fixed-chat PDF delivery after full name and explicit confirmation; generate unique demo codes/QRs and show the actual Telegram result in Streamlit. Migration 009/010, `TELEGRAM_CHAT_ID` config, live `sendMessage` check and fictitious-customer E2E completed.

## Acceptance criteria

- No PDF is sent just because a quote is displayed. The Agent requests a full name and current-turn explicit confirmation first; checkout independently rejects missing confirmation/name. E2E verified the name/confirmation dialogue before sending.
- Checkout sends only to the configured fixed chat ID, never one supplied by the model/browser, and rejects expired, foreign-session or consumed quotes.
- The PDF is derived from PostgreSQL quote data and includes quantity, total and unique QR codes; it is clearly synthetic and no payment or reservation occurs.
- `SENT` is shown only with Telegram's returned `message_id`; a real rejection or uncertain timeout is reported honestly. Uncertain outcomes are not resent.
- Automated tests mock Telegram and cover SQL idempotency. The authorized E2E used `Cliente Ficticio BoletoAI`, one synthetic event, and the fixed demo chat.

## Verification and progress

- Existing suite: `.venv/bin/python -m unittest discover -s tests -v`; isolated PostgreSQL harness: `bash scripts/db_test_isolated.sh`. New SQL behavior must have numbered transactional migration and test coverage.
- TQD-01–03 were committed as `39c64a2` and deployed as a dashboard-triggered quote send. TQD-04/05 replaced that interface/contract with Agent-owned orchestration and quote-only active scope; local deployment completed on 2026-11-29.
- Historical verification: 49 unittest cases (48 passed, 1 existing database integration test skipped); isolated PostgreSQL harness passed migration 008 and `tqd01_quote_delivery.sql`; workflow/syntax checks passed. No live Telegram/provider request or non-isolated database write was made.
- Automated tests mock Telegram; live calls were limited to the explicitly authorized fixed-chat connection check and fictitious quote-PDF demonstration.
- TDD is not configured. TQD-06 crosses Streamlit state, AI validation tool, deterministic n8n HTTP branch, checkout, migration, PDF renderer and Telegram response handling. Single writer, no parallel writers.
- Delivery strategy `ask-on-risk`; user selected chain strategy `stacked-to-main` only if PRs are later authorized. This cohesive cross-boundary work unit is 980 authored changed lines (569 additions, 411 deletions); keep tests/docs with the behavior rather than split dependent tool wiring into non-functional slices. No push/PR is authorized now. Current branch: `fix/chat-session-reviewable`.
- Engram mirror is pending session-registration recovery; this local task document is authoritative meanwhile.

## Deployment result

- Configured `TELEGRAM_CHAT_ID=1574816832` in ignored `.env` without reading/displaying it; existing BotFather token remains secret.
- Applied migrations 009/010, rebuilt/recreated app and checkout, imported/published chat and checkout workflows, and restarted n8n. Both workflows are active; Compose and app/n8n health checks pass.
- OpenRouter is now the only model connected because the user confirmed its new API key is in n8n; Gemini remains configured but disconnected temporarily. A read-only catalog query from Streamlit succeeded with the new OpenRouter credential and returned five grounded synthetic rows. The previous full Telegram E2E succeeded with Gemini 3 Flash Preview before this requested provider switch.
- Verification: `.venv/bin/python -m unittest discover -s tests -v` — 57 tests, 56 passed and 1 PostgreSQL-dependent legacy purchase test skipped; `bash scripts/db_test_isolated.sh` — passed migrations 001–010 and SQL tests; workflow contract/orchestration, Node/shell/JSON and diff checks passed.
- Historical TQD-01–05 used one-time bot links and polling. TQD-06 removes those operations from the active workflow; legacy tables/code remain dormant. No Telegram `getUpdates` polling is used by quote delivery.
- Verification before the E2E: `.venv/bin/python -m unittest discover -s tests -v` — 57 tests, 56 passed and 1 PostgreSQL-dependent legacy purchase test skipped; isolated DB harness passed migrations 001–010 and SQL regression tests; workflow contract/orchestration, Node/shell/JSON and diff checks passed.
- Live Telegram evidence: one `sendMessage` connection check succeeded with `message_id=4`. The Streamlit AppTest then created a persisted synthetic quote, prompted for a fictitious name/confirmation, and reached the fixed chat through checkout `sendDocument`; Telegram returned `message_id=5`, and Streamlit displayed it. PostgreSQL has one quote PDF delivery recorded as `SENT` with the same message ID and one unique ticket code. No purchase, reservation, stock update or payment occurred.
- Later chat-query retries were blocked before checkout: n8n logged `The service is receiving too many requests from you` from the model provider, and no additional Telegram delivery row was created. This is a provider quota/rate-limit condition; Telegram connection and the successful PDF delivery remain verified. Retry after provider limits reset or use a provider credential with available quota.

Deployment and the two live messages were explicitly authorized by the user. The messages used only a generic connection check and the fictitious E2E customer/quote.
