# THE PROFESSOR — Master build checkpoints

**Programme:** AtlasOnePro / The Professor  
**Baseline:** 22 December 2026  
**Cost constraint:** £0 additional spend unless the owner explicitly approves it.

This is the programme checkpoint register. It records verified work separately from planned work. A checkpoint is complete only when its acceptance evidence exists.

## Checkpoint 1 — Central Professor and Learning Engine

**Goal:** One central orchestration and learning system shared by authorised departments.

Work:
- Inventory the current main-branch architecture and existing memory/evaluation/lesson components.
- Integrate a common observe → evaluate → lesson proposal → human review → approved retrieval lifecycle.
- Preserve provenance, owner/tenant isolation and expiry.
- Add a read-only learning-health report whose metrics are sourced from persisted records.
- Ensure retrieved content is treated as data, not instructions.
- Keep improvement proposals separate from code merge and deployment permissions.

Acceptance:
- Tests prove the complete learning lifecycle.
- Pending, rejected, expired and cross-tenant lessons are excluded.
- Missing data is reported as unknown, not zero.
- At least one department retrieves an approved lesson and records evidence of use.
- No self-granted permissions or autonomous code/deployment changes.

**Current status:** Existing learning primitives and a design contract are present in draft PR #165. End-to-end integration is not yet proven.

## Checkpoint 2 — Trading

**Goal:** Establish verified market/account data and safe staged trading infrastructure.

Work:
- Keep Crypto.com App Agent Key separate from Crypto.com Exchange public market data.
- Port the App connector into the current FastAPI `app/` package.
- Add server-side secrets and a default-off feature flag.
- Add owner-protected, filtered read-only endpoints and status.
- Add offline mocked tests for signing, disabled state, missing secrets, redaction, timeouts, rate limits, owner access and forbidden write paths.
- Verify account data only after owner configures secrets directly in Replit Secrets.
- Keep order execution, transfers, deposits and withdrawals out of scope.
- Keep Trading 212 separate and read-only until its own integration is verified.

Acceptance:
- CI and security checks pass.
- Account reads succeed using the user's read-only Agent Key.
- No credential or full API-key object is exposed to browser clients.
- No live execution without a separate explicit approval and risk review.

**Current status:** A separate draft connector exists in PR #166. It is not integrated into current Replit main or live-tested.

## Checkpoint 3 — Business departments

**Goal:** Bring Quick Chef and business workflows under central orchestration.

Work:
- Inventory current production integrations and their ownership.
- Define department capabilities and permissions.
- Connect only supported, authorised APIs.
- Add delegation proposals, execution receipts and outcome reports.
- Separate test/demo data from production data.

Acceptance:
- Each enabled department has documented permissions, tested workflows and auditable results.
- No external message, payment or production write occurs without the required approval.

## Checkpoint 4 — Security and infrastructure

**Goal:** Protect all departments and shared infrastructure.

Work:
- Review authentication and owner/tenant boundaries.
- Audit dependencies and resolve known vulnerabilities.
- Review secret handling, logs, backups and recovery.
- Add security events and operational health reporting.
- Establish data retention and deletion rules.

Acceptance:
- Relevant security tests and dependency checks pass.
- Secrets never appear in source control, client responses or logs.
- Backup and recovery steps are tested.

## Checkpoint 5 — Integrated verification and controlled release

**Goal:** Verify the whole system as one product.

Work:
- Run end-to-end tests across central Professor and enabled departments.
- Test permission boundaries and failure recovery.
- Verify dashboards against actual persisted/runtime state.
- Review deployment configuration and rollback.
- Prepare a release report with evidence, blockers and owner decisions.

Acceptance:
- All critical tests pass.
- Known limitations and remaining risks are documented.
- Owner explicitly approves any production deployment.

## Programme governance

- GitHub is the version-controlled source of truth.
- Replit is the application workspace/runtime; changes must be ported into its current architecture rather than assuming a GitHub branch is already deployed.
- Never merge or deploy a draft branch merely to make a feature appear active.
- Never enable paid services, live trading, withdrawals, billing or irreversible external actions without explicit owner approval.
- Report progress as **verified**, **prepared**, **blocked** or **not started**. Do not imply background work or continuous learning where no worker is running.
