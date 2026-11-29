# Demo purchase PDF and event names

## Objective

Complete the demo purchase flow with an explicit simulated-payment confirmation, collect ticket-holder details, deliver a PDF containing one QR per ticket to the verified Telegram chat, and show human-readable catalog event names to the user and bot.

## Problem and rationale

The current checkout skips any payment step and reserves demo inventory immediately after confirmation. It sends QR PNGs rather than a ticket PDF. The catalog already has 12 distinct human-readable synthetic event names, but the chat evidence formatter can return only `DEMO-00x` IDs, which the UI then displays as the event name. Those seeded names are user-visible demo labels, not real event claims.

## Current scope update

The user has now limited the active product to catalog discovery, quotation and quote delivery orchestrated by the n8n AI Agent. DPP purchase/PDF code and data stay in the repository/database for possible future use, but the dashboard purchase form and active purchase actions must be hidden/disabled. The earlier DPP-05 purchase handoff is superseded; the agent must not direct users to buy.

**Scope precedence:** the historical purchase requirements, acceptance criteria, and deployment notes below document completed past work only. They are not active acceptance criteria. TQD-04/05 now require a quote-only UI and HTTP contract; do not reactivate purchase, reservation, payment, PDF, phone collection, or stock mutation paths.

## Scope and decisions

- Payment is **simulated only**: no gateway, card details, financial transaction, or real payment status. Keep truthful UI text that the catalog/tickets are demo and no money is charged; never represent synthetic offers as real.
- The user explicitly chose not to store national ID in clear text and requires the purchase request to remain behind n8n. Because n8n may retain webhook bodies, encrypt all personal fields (phone, first/last name, cédula) in Streamlit before they enter n8n, using a fresh AES-GCM key wrapped by an RSA-OAEP public key. Mount the public key only in `app`, the private key only in `checkout`, and neither in n8n. Checkout decrypts only for validation/PDF, never persists raw cédula, and may retain a keyed HMAC fingerprint for retry consistency. Never log raw data or forward it to the AI Agent.
- Ticket PDF includes first name, last name, national ID, event, locality, unique ticket code, and one QR per ticket. Use a single PDF with one page per ticket, sent once as a Telegram document to the previously verified private chat.
- Keep purchase writes in deterministic checkout/PostgreSQL, outside the AI Agent. Confirm simulated purchase only after the explicit UI action and a server-validated no-charge acknowledgment; preserve the current atomic reservation/stock behavior and never reserve twice on delivery retry.
- Treat uncertain Telegram delivery as uncertain; never automatically resend and risk duplicate documents.
- Event names are already human-readable in the seed and synthetic. Preserve `DEMO-001` through `DEMO-012` as stable internal IDs and include `nombre_evento` (plus useful display fields) in bot/dashboard evidence. Keep demo labeling visible; do not rename rows to real event claims.
- Do not call Telegram or a payment provider in tests; no real purchases, contacts, or credentials.

## Work units

- [x] DPP-01 — Add hybrid personal-data encryption in Streamlit, private-key decryption only in checkout, server-validated demo-payment authorization, and personal details. Persist no raw cédula; use a keyed HMAC for retry consistency. Commit `a4eb38b`; parent and independent checks passed. Local keys were generated later during deployment; no real payment/Telegram operation was run.
- [x] DPP-02 — Generate a multipage PDF with one unique QR per ticket and deliver it via Telegram `sendDocument`; preserve idempotency and safe retry behavior. Commit `4dcda06`; tests and independent review passed. No real Telegram delivery was attempted.
- [x] DPP-03 — Return seeded `nombre_evento` and other user-facing catalog fields to the chat evidence/dashboard while preserving event IDs as internal keys. Commit `d114481`; names are synthetic and retain their `(DEMO)` label; IDs remain stable.
- [x] DPP-04 — Add safe checkout-workflow update support, preserving its header credential and encrypted-data contract. Require exactly one named credential and fail closed if workflow ID/name or credential ID differs. Core commit `ba61b38`; export-capture fix commit `cd3208d`; checkout workflow update, publish, and restart succeeded locally.
- [x] DPP-05 — Historical purchase handoff to the demo form was implemented in commit `6f2f1bb`; it is superseded by the current quote-only scope. Do not send users to the purchase form while TQD-04/05 are in progress.

## Local deployment status

- DPP-01–05 and the local demo deployment were completed historically. The checkout publisher fix is in `cd3208d`; current quote-only work will hide/disable purchase entry points without deleting historical code or records.
- Migration `007` was applied and the local personal-data keys were generated. App and checkout were rebuilt; the chat and checkout n8n workflows were imported/published and n8n restarted. The checkout update used `--update`, retained the stable workflow ID, and preserved the existing credential bindings.
- Workflow and credential readback passed; both chat and checkout workflows are active, and app/n8n health endpoints are OK. This confirms local deployment only: no real purchase/payment-provider operation occurred, no Telegram message/document was sent, and live ticket/PDF delivery was not tested.

## Acceptance criteria

- Historical only (superseded): user could review a quote and authorize a demo purchase after entering identity/contact details.
- The server rejects confirmation without explicit demo-payment authorization and valid required personal fields; only ciphertext for phone/name/surname/cédula traverses n8n.
- Only after that authorization does the existing deterministic transaction reserve capacity and create the same stable ticket IDs; delivery retries do not create a second reservation or decrement stock again.
- A Telegram delivery retry re-sends the simulated-payment acknowledgment and encrypted personal-data envelope; checkout verifies the same cédula HMAC and does not reserve again.
- A PDF contains the purchaser's first/last name and national ID, event/locality, one distinct QR/code per ticket, and a truthful demo/no-charge mark. Telegram delivery is one document, not separate PNG photos.
- Raw personal fields are encrypted before n8n; raw national ID is never logged or persisted and is decrypted only in checkout to create/send the PDF. A keyed HMAC fingerprint may be retained only to validate the same ID on delivery retry; the private key is not mounted into n8n.
- Open-ended event discovery displays the descriptive seeded synthetic event name (with its `(DEMO)` label) instead of `DEMO-00x`; IDs and all quote/reservation references remain unchanged.
- No real-payment provider integration, live payment, or unmocked Telegram delivery is added.
- Historical only (superseded): purchase intent directed users to a demo form. The active Agent instead explains that purchases are inactive and only quotes can be prepared/shared.
- The existing published checkout workflow must be updateable from `n8n/checkout.json` without recreating it, losing its credential binding, exposing credential values, or changing its stable workflow ID.

## Verification and progress

- DPP-01–05 are committed as `a4eb38b`, `4dcda06`, `d114481`, `ba61b38`, `cd3208d`, and `6f2f1bb`; all have offline checks and independent review. DPP-03 changed no seed or migration.
- DPP-01 retry/key-generation regressions passed. Full unit suite: 38 passed, 1 existing database integration test skipped. `bash scripts/db_test_isolated.sh` passed including migration 007/HMAC constraints. No real payment/Telegram operation occurred.

- Existing suite: `.venv/bin/python -m unittest discover -s tests -v`; one checkout database test is skipped unless its local fixture is enabled.
- Focused database regression: `bash scripts/db_test_isolated.sh`; add migration `007` and transactional SQL tests only if a schema change is needed.
- DPP-02 offline tests cover PDF bytes/pages, unique opaque QR inputs, accented/long names, early rejection of unsupported font characters, the decimal Telegram size boundary, multipart `sendDocument`, and rejected/uncertain delivery classifications. Full suite passed 34 tests, 1 existing PostgreSQL integration test skipped. The existing optional PostgreSQL regression covers same-ticket retry/no double reservation; live Telegram is not tested.
- Historical DPP-05 verification used `node tests/test_workflow_quote_fallback.js`; that fallback-specific test was replaced by `tests/test_workflow_agent_orchestration.js` for TQD-04. Current quote-only scope is implemented locally and remains pending parent verification; no live provider, database, Telegram, payment, or purchase operation was run.
- Do not use `.env` values in output. Do not run actual Telegram or payment-provider requests.
- Route: delegated direct implementation; understanding/writing crosses `app/checkout_ui.py`, `app/checkout_api.py`, `app/telegram_checkout.py`, asymmetric-key helper/setup, DB migration/tests, n8n checkout workflow, dashboard evidence, SPEC/PLAN/TASKS, and docs. Single writer; no parallel writers.
- DPP-04 route: delegated direct writer for the checkout publisher and offline credential-preservation test; update mode must be explicit and name/ID conflicts must fail closed.
- Independent DPP-04 review found no blockers after stable ID/name checks and clean export capture were added. Offline fixtures cover credential cardinality, stale credential ID, object/array exports, and both ID/name conflicts.
- The first local `--update` attempt stopped before import because n8n CLI status text contaminated the captured JSON. After the fix, local `--update` successfully imported/published `BoletoAIDemoCheckout` and restarted n8n. Readback confirmed both checkout workflows active and the correct existing credentials on the protected nodes. The chat workflow was also imported/published; app/n8n health checks and workflow/credential readback passed.
- Final DPP-04 checks: full suite 38 passed, 1 existing PostgreSQL test skipped; isolated migration suite passed; shell/Node/JSON syntax and `git diff --check` passed. Compose config, app/n8n health, and private-key mount were verified. No real Telegram delivery or simulated purchase was executed.
- TDD is not configured. Delivery strategy `ask-on-risk`; chain strategy is `stacked-to-main` only if PR slicing is later authorized. DPP-01 is 706 changed lines because encrypted PII transport, consent gating, migration, docs, and regression tests form one coherent security boundary; splitting it would leave incomplete states. The 400-line heuristic is advisory, not a cap. Current branch is `fix/chat-session-reviewable`; no push/PR is authorized.
- Engram mirror is pending until session registration succeeds; local document is authoritative meanwhile.

## Next step

TQD-04/05 are implemented locally and pending parent verification; keep historical purchase/PDF code and records dormant. Dashboard: `http://localhost:8501`; no actual Telegram document or payment has been sent. Engram mirror is pending; this document remains authoritative meanwhile.
