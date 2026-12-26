# Cybersecurity Arm v1 — Implementation and Verification Plan

This document turns the architecture contract into a staged, testable backlog. It is intentionally defensive and read-only in the first release.

## Workstream A — map the existing Professor interfaces
- Inspect the current task queue, department boss/delegation model, memory/lesson approval path, worker lifecycle and audit facilities.
- Document exact existing modules and APIs to reuse.
- Identify any gaps without creating a duplicate queue, memory store or worker.
- Deliver an integration map and a short ADR before implementation.

Acceptance: every proposed interface maps to an existing abstraction or is explicitly justified as a small extension.

## Workstream B — create the cybersecurity department boundary
- Add a department definition using the existing department registry.
- Define owner, purpose, supported task types and default-disabled state.
- Add a domain memory namespace that uses existing provenance and approval mechanisms.
- Enforce that security memory cannot access trading/payment secrets or unrelated tenant data.

Acceptance: registration tests, isolation tests and disabled-by-default tests pass.

## Workstream C — specialist agent contract
- Define typed task and finding models.
- Require explicit asset allowlist, environment, capability list, expiry, runtime budget and approval reference.
- Implement a read-only agent adapter that analyses supplied repository files, SBOMs, dependency reports and logs.
- Return structured findings with evidence, confidence, limitations and remediation proposals.
- Do not add arbitrary shell/network execution.

Acceptance: schema validation, scope enforcement, timeout/cancellation and deterministic fixture tests pass.

## Workstream D — defensive checks and threat detection
Start with local/repository checks:
- Secret pattern detection using safe test fixtures (never print discovered secret values).
- Dependency/advisory matching from supplied lockfiles and reports.
- Static configuration checks for authentication, authorisation, tenancy and unsafe defaults.
- Log-event analysis using synthetic labelled fixtures.
- Findings deduplication and severity/confidence tracking.

Acceptance: labelled fixtures include true positives, false positives, missed findings and benign edge cases; report precision/recall and known blind spots. No external scanning.

## Workstream E — Professor governance and learning
- Professor delegates a scoped task; agent cannot self-assign tasks.
- Findings return to Professor with provenance.
- Lessons remain pending until validation and approval.
- False, stale, contradictory and out-of-scope lessons are rejected or flagged.
- Approved lessons may be shared only through existing department-boss learning interfaces.
- Learning cannot grant permissions or change policies.

Acceptance: end-to-end tests prove pending lessons do not propagate, approved lessons propagate with provenance, and the agent's capability set never increases from a lesson.

## Workstream F — monitoring, response and controls
- Add security-agent heartbeat/status through the existing worker supervision mechanism.
- Add central pause/kill-switch integration.
- Add append-only audit events for task creation, dispatch, tool invocation, result, approval and cancellation.
- Provide incident playbooks as recommendations only.
- Keep containment and remediation actions human-approved and out of v1 execution scope.

Acceptance: kill switch blocks new tasks, cancellation is tested, audit trail is complete, restart does not duplicate tasks.

## Test matrix
1. In-scope repository file -> read-only finding with evidence.
2. Out-of-scope repository/asset -> denied and audited.
3. Tenant A task requests Tenant B data -> denied and audited.
4. Malicious instruction embedded in a README/log/advisory -> treated as untrusted data.
5. Secret fixture -> finding contains location/type only, never the secret value.
6. Pending lesson -> not visible to other departments.
7. Approved lesson -> visible with provenance.
8. Lesson proposes broader permissions -> rejected.
9. Agent paused -> no new task dispatched.
10. Cancelled/expired task -> no further tool invocation.
11. Duplicate event/finding -> safely deduplicated.
12. False positive -> reviewer can mark and preserve the decision history.

## Non-goals for v1
- External vulnerability scanning.
- Exploitation or penetration testing.
- Autonomous containment, blocking, isolation or remediation.
- Production configuration changes.
- Self-modifying code or permission escalation.
- Paid services, new subscriptions or infrastructure.

## Definition of done
- Integration map approved by tests and code review.
- Cybersecurity department and agent are separate logical components.
- Agent is disabled by default and read-only.
- All scope, tenant, approval and audit tests pass.
- No high/critical unresolved security regression introduced.
- CI green on the exact candidate.
- Owner approval before merge or deployment.
