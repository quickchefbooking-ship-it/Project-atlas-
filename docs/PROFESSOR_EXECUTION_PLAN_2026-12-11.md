# THE PROFESSOR — 10-point execution tracker (11 December 2026)

This plan is governed by the existing Professor architecture and the two-way communication contract. It is a working sequence, not a claim that the listed capabilities are already deployed.

## Programme rules
- Preserve existing work; inspect before changing.
- GitHub-first; use Replit only if essential.
- No production deployment, merge to main, live trading, live payment activation, or external side effects without explicit approval.
- Keep all reasoning, evidence, memory and execution tenant-scoped and owner-authorized.
- Treat retrieved material and user feedback as untrusted evidence until independently reviewed.
- Keep provider calls outside database write transactions.
- Record test evidence against the exact commit SHA; do not infer success from a different branch or commit.

## Execution tracker

| # | Workstream | Status | Exit evidence |
|---|---|---|---|
| 1 | Baseline architecture and branch review | Verified | Existing APIs, repositories, security controls and branch boundaries inspected. |
| 2 | Two-way communication contract | Documented; CI passed | Contract in docs/PROFESSOR_TWO_WAY_COMMUNICATION_CONTRACT.md; exact-head core tests and security audit green. |
| 3 | Conversation + audit write consistency | Implemented; atomicity CI passed | Conversation + audit share one caller-owned transaction; failure-injection test proves rollback. Point 4 additionally completes the request record inside this same transaction. Exact-head CI passed for recorded commits; retain regression coverage. |
| 4 | Idempotent request lifecycle | In progress — P0 | Durable tenant/owner-scoped reservation, canonical payload hash, completed-response replay, changed-payload conflict, pending duplicate protection, and atomic request+conversation+audit completion implemented. Remaining: concurrency, cross-tenant/owner isolation, timeout/interruption/reconciliation, privacy/retention and migration review. |
| 5 | Authenticated two-way gateway | Open — P1 | Server-verified identity, bounded envelope, correlation ID, scoped evidence and audit provenance; no client-supplied tenant or permissions. |
| 6 | Gateway security and recovery | Open — P1 | Tenant-isolation, replay, injection, timeout, interruption and recovery tests pass. |
| 7 | Professor-to-paper-trading integration | Open — P2 | Approved strategy maps to paper-only engine with preserved reviewer, candidate hash, account scope and risk controls. |
| 8 | Learning benchmark | Open — P2 | Baseline and post-lesson benchmark reports show measured accuracy, evidence quality, calibration, instruction following and security results. |
| 9 | Controlled department interfaces | Open — P3 | QuickChef, Business Operations and Cybersecurity contracts pass permission, isolation and audit tests. |
| 10 | AtlasOnePro integration and release assurance | Open — P4 | Authenticated central interface, monitoring, regression/security evidence and explicit go/no-go review. |

## Immediate P0 implementation notes

Historical defect note (resolved in current branch): the conversation endpoint previously risked committing the turn before the audit append. The repositories now support caller-owned transaction management, and the endpoint writes the conversation pair, audit entry and completed idempotency response within one `BEGIN IMMEDIATE` transaction. The failure-injection test verifies the conversation and audit writes roll back together. Keep the provider call outside the write transaction.

Implemented lifecycle (with remaining assurance work):
1. Validate verified principal and bounded request.
2. Reserve a unique idempotency key scoped to tenant and owner, with a canonical request hash.
3. If the key already exists with the same hash, return the existing completed result or a bounded in-progress response; if the hash differs, return conflict.
4. Run reasoning outside the database write transaction.
5. Persist the complete user/assistant turn, audit-chain entry and terminal lifecycle state atomically.
6. On failure, retain a durable recoverable state without blindly repeating provider work.
7. Add concurrency and failure-injection tests before moving to gateway work.

Do not persist raw prompts or answers in the audit/lifecycle record where hashes and bounded metadata suffice. Keep execution disabled.

## Current verified boundary

PR #130 remains a draft development change. Its recorded exact-head GitHub Actions runs for Atlas core tests and security audit completed successfully. This validates the current branch at that SHA only; it does not mean the P0 code, gateway, department integrations or deployment are complete.