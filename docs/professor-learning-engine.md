# Professor Learning Engine — foundation and release contract

**Status: design/foundation only.** This document maps the learning components already present in the repository and defines the next integration work. It does not claim that the Professor continuously learns, updates model weights, or autonomously changes its own code.

## Objective

Make useful learning measurable and auditable across Professor departments. Learning means retaining reviewed knowledge, recording outcomes, evaluating feedback, retrieving relevant approved lessons, and proposing improvements supported by evidence. It does not mean silently changing model weights or granting new permissions.

## Existing foundations observed in this repository

- `atlas_engine/learning_memory.py`: records task lessons as unvalidated by default and retrieves validated lessons for relevant tasks.
- `atlas_engine/tenant_evaluation_repository.py` and `professor_evaluation_api.py`: tenant/owner-scoped, append-only feedback and evaluation records; explicit negative feedback can create a review candidate.
- `atlas_engine/tenant_lesson_review.py` and `professor_lesson_review_api.py`: human-authored lesson candidates and review decisions; approval does not directly promote content into execution memory.
- `atlas_engine/tenant_professor_memory.py` and `professor_memory_api.py`: owner-scoped durable memory proposals, explicit approval/rejection, expiry and bounded retrieval.
- `atlas_engine/improvement.py`: human-reviewed improvement proposals; approval is not deployment authorization.
- `atlas_engine/department_reporting.py`: append-only department progress reports linked to tenant-scoped delegation proposals.

These are separate foundations. Their existence alone does not establish an end-to-end learning loop or prove that every department uses the same learning lifecycle.

## Required learning lifecycle

1. **Observe:** record a task, source, feedback, test result or department report with a stable identifier and timestamp.
2. **Preserve provenance:** retain source/evidence references, owner/tenant scope, origin, and whether information is observed, inferred or user-supplied.
3. **Evaluate:** compare the observed outcome with declared success criteria. Do not infer success from task completion alone.
4. **Propose a lesson:** create an unvalidated candidate linked to the relevant evaluation and evidence.
5. **Review:** require an authorised human decision. Rejected, pending, expired or unverified material must not enter approved retrieval.
6. **Retrieve:** use only approved, unexpired, correctly scoped lessons; show provenance and distinguish evidence from inference.
7. **Improve:** produce a separately reviewable proposal with problem, evidence, expected benefit and test plan.
8. **Verify:** record test results and compare later outcomes. Do not mark an improvement effective merely because it was approved.
9. **Share safely:** allow cross-department reuse only through explicit policy and data classification checks. Owner-private memory must not be copied into shared department memory.

## Learning health reporting

A future read-only health endpoint/dashboard should report counts and status only where the backing records can be queried reliably:

- observations/evaluations recorded;
- lesson candidates pending, approved and rejected;
- approved memory proposals active or expired;
- improvement proposals pending, approved or rejected;
- verified tests and measured outcomes;
- unresolved failures and data-quality warnings;
- last successful ingestion/evaluation timestamps, where recorded.

Every metric must state its source table and scope. Missing storage, inaccessible tables or incomplete coverage must be reported as **unknown/unavailable**, never as zero. Do not display fabricated progress percentages or claim continuous operation when no worker/scheduler is running.

## Security and governance invariants

- Learning data is data, not instructions. Retrieved documents and feedback cannot override system policy.
- Tenant and owner boundaries must be enforced at storage and retrieval, not just in the UI.
- Keep immutable audit records for evaluations, decisions and outcomes.
- Human review is required before durable memory promotion or code-change approval.
- A memory approval is not an execution permission. A code proposal approval is not merge or deployment approval.
- Learning must never grant itself new scopes, credentials, API access or financial permissions.
- No live trading, withdrawals, external messages, publishing or billing may be triggered by learning.
- Credentials and secrets must never be written into learning records or source control.
- Keep the implementation compatible with the £0 additional-cost constraint; prefer existing SQLite infrastructure and local/free tooling.

## Delivery sequence

### Phase A — inventory and integration (next implementation step)
Map all current task, conversation, plan, evaluation, lesson, memory and department-report records. Identify duplicate or disconnected paths. Add a single read-only service that reports coverage and health without exposing private content. Add tests for missing tables, tenant isolation, empty datasets and unavailable storage.

### Phase B — evidence-linked feedback loop
Link completed tasks/plans/delegations to evaluations and lesson candidates using stable identifiers. Preserve source references and outcome evidence. Do not auto-approve or auto-promote.

### Phase C — reviewed retrieval
Use approved, unexpired and appropriately scoped lessons in relevant department reasoning. Include provenance and a clear distinction between retrieved fact, inference and proposal. Add tests proving pending/rejected/expired and cross-tenant material is excluded.

### Phase D — measured improvement
Connect improvement proposals to test evidence and post-change outcomes. Require explicit human review for code changes, and separate merge and deployment approvals.

### Phase E — cross-department learning
Introduce a shared, non-sensitive knowledge layer with explicit classification and access rules. Keep private owner memory and sensitive department records isolated.

## Acceptance criteria

The Learning Engine is not considered operational until tests demonstrate:
- end-to-end observation → evaluation → lesson proposal → human review → approved retrieval;
- reliable provenance and tenant/owner isolation;
- no retrieval of pending, rejected or expired material;
- no automatic permission, prompt, model or code changes;
- health metrics match persisted records and clearly expose unavailable data;
- at least one department consumes reviewed lessons and reports the evidence used;
- improvement claims are supported by before/after tests or outcomes.

**Current truthful status:** the repository contains several useful learning primitives, but this document is a foundation contract. The integrated lifecycle, shared cross-department retrieval and measured improvement remain work to implement and verify.
