# Chat quotation session

The dashboard sends an unregistered conversation UUID, so catalog queries work but exact quotations fail. Streamlit signs each chat turn; the checkout sidecar must verify and consume the attestation, register/refresh the owned chat session, then forward only sanitized chat fields to n8n. Keep proof out of n8n execution input, checkout, stock, and prior quote expiry unchanged.

## Work unit

- [ ] CQS-01 — Proof-free ingress is implemented and isolated proxy/SQL tests pass. Local Git is initialized, but native review START returned `lens_context_budget_exceeded` for the 48-file/3723-line root commit; no review authority or live deployment was created. Continue only after splitting into smaller reviewable work-unit commits on a new local branch, preserving the current branch.

Acceptance: the first turn provisions an owned session; the same owner can refresh it; mismatched ownership stops before the agent; n8n receives no nonce, attestation, or reusable per-session proof; quoting the requested synthetic event does not reserve inventory or extend existing quotes. The proxy test verifies the exact sanitized body, and the workflow template contains no proof fields. Python tests (14 discovered, 13 passed, 1 database-gated checkout test skipped) and isolated PostgreSQL migrations/tests passed. No external providers or live services changed. No project TDD mode has been established. Git history restructuring and native review consent remain unresolved.
