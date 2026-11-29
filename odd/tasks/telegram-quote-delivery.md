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
- [ ] TQD-04 — Connect the AI Agent to exact quote calculation and constrained quote-delivery intent/status tools; remove dashboard delivery initiation and the duplicate post-Agent quote writer. Update prompt/contract and credential merge to keep inputs safe. Implemented locally and passed parent review; pending local commit.
- [x] TQD-05 — Hide the purchase form and block active purchase prepare/confirm actions while retaining existing code, migrations and records. Verified locally; not deployed.

## Acceptance criteria

- No message is sent merely because the quote was displayed; the user explicitly requests Telegram delivery, the Agent calls the one-time intent tool, and the user opens the bot link.
- The bot sends only after Start in a private chat. The recipient is that Telegram `chat_id`; the quote-delivery action does not request or use a phone number. After Start, the user returns to chat and the Agent calls the status tool to poll/send.
- The message uses the persisted quote’s event, locality, quantity, exact COP breakdown and expiry—not browser totals or model-generated monetary prose.
- Wrong session, wrong quote, expired quote/intent, replayed token, non-private chat, or unauthorized update cannot disclose a quote.
- Duplicate updates do not intentionally create duplicate sends. Uncertain Telegram outcomes are left uncertain and not blindly retried.
- No purchase, reservation, stock mutation, payment, phone prompt, or actual Telegram/provider call is introduced in tests. Agent tools expose only catalog, quote calculation, and constrained quote-delivery actions, never a purchase or arbitrary message/destination.

## Verification and progress

- Existing suite: `.venv/bin/python -m unittest discover -s tests -v`; isolated PostgreSQL harness: `bash scripts/db_test_isolated.sh`. New SQL behavior must have numbered transactional migration and test coverage.
- TQD-01–03 were committed as `39c64a2` and deployed as a dashboard-triggered quote send. TQD-04/05 replace that interface/contract locally with Agent-owned orchestration and quote-only active scope. This change was not imported, published, or deployed.
- Historical verification: 49 unittest cases (48 passed, 1 existing database integration test skipped); isolated PostgreSQL harness passed migration 008 and `tqd01_quote_delivery.sql`; workflow/syntax checks passed. No live Telegram/provider request or non-isolated database write was made.
- Mock all Telegram methods. No live Telegram send or quote delivery without a separate explicit authorization.
- TDD is not configured. Route is delegated direct implementation because TQD-04/05 cross chat UI/state, AI tool graph, n8n checkout contract, API, Telegram update polling, migrations and tests. Single writer, no parallel writers.
- Delivery strategy `ask-on-risk`; user selected chain strategy `stacked-to-main` only if PRs are later authorized. This cohesive cross-boundary work unit is 980 authored changed lines (569 additions, 411 deletions); keep tests/docs with the behavior rather than split dependent tool wiring into non-functional slices. No push/PR is authorized now. Current branch: `fix/chat-session-reviewable`.
- Engram mirror is pending session-registration recovery; this local task document is authoritative meanwhile.

## Next step

Verification: `.venv/bin/python -m unittest discover -s tests -v` — 55 tests, 54 passed and 1 existing PostgreSQL-dependent purchase test skipped; `bash scripts/db_test_isolated.sh` — passed; `node tests/test_workflow_agent_orchestration.js`, Node/shell syntax and `git diff --check` — passed. No provider/Telegram call, active database mutation, import, publish, restart, deployment, or commit occurred. TQD-04/05 remain local pending parent verification. Model tool selection was not externally live-tested.
- Parent review found that `quote_delivery_status` polled globally for any existing intent, including terminal/expired intents, which could consume unrelated updates. The correction now returns terminal states without polling, maps expired pending intents to `EXPIRED` without polling, and polls only active pending intents. Focused quote-delivery tests: 13 passed; full suite: 55 tests, 54 passed, 1 existing purchase/PostgreSQL test skipped; isolated DB harness passed; `git diff --check` passed. No live service/database call or commit occurred. TQD remains pending parent verification.
- Final scope review found the shared poller still processes legacy purchase `/start` updates and could ask for a phone during quote status checks. Gate that legacy branch off for quote-only polling and cover it offline before commit.
- TQD-04 scope correction: quote status now invokes polling in quote-only mode. The shared update processor still claims valid quote intents, but does not query legacy purchase links or process contact verification in this mode; default legacy behavior remains preserved for future reactivation. Regression coverage confirms an unrelated purchase `/start` and contact update cannot trigger a phone prompt. Focused quote tests: 14 passed; full unittest suite: 56 passed, 1 existing PostgreSQL-dependent purchase integration test skipped; isolated DB harness passed; `git diff --check` passed. No live service/database call or commit occurred. TQD-04 remains pending parent review.
- Final independent review found no blocker to commit. Operational limitation: Telegram `getUpdates` shares a global cursor, so a quote poll can consume and ignore unrelated bot updates even though legacy purchase/contact handling is disabled in quote-only mode. The bot is used here solely for quote delivery; any future parallel bot-update consumer needs coordination or a separate bot. Agent tool selection and actual Telegram delivery remain unverified against live services. No changes were deployed or messages sent.

Parent review and any deployment require separate authorization. No live Telegram send is authorized for validation.
