# Professor Cybersecurity Arm — Architecture Contract (v1)

## Status
Design and implementation contract. This branch is based on the Checkpoint 3 development line. It is not merged or deployed.

## Purpose
Create a distinct defensive cybersecurity department and specialist agent governed by THE PROFESSOR's central control plane. The arm owns security-domain operations; the Professor owns cross-department coordination, prioritisation, lesson governance and permission policy.

## Logical architecture

```text
Owner
  | objectives, approvals, emergency stop
  v
THE PROFESSOR — central control plane
  | scoped task + capability token + asset scope
  v
Cybersecurity Department
  | task policy, domain memory, playbooks, evidence store
  v
Cybersecurity Specialist Agent
  | read-only analysis / approved local checks
  v
Explicitly allowlisted owned assets
  |
  v
Structured finding + evidence + confidence + provenance
  |
  v
Professor review -> approved lesson proposal -> shared memory
```

## Responsibility boundaries

### THE PROFESSOR
- Accepts owner objectives and creates scoped tasks.
- Delegates only tasks permitted by the cybersecurity policy.
- Receives structured findings and decides prioritisation.
- Reviews learning proposals and provenance before shared-memory promotion.
- Cannot silently expand the agent's capabilities or override owner approval requirements.

### Cybersecurity Department
- Maintains asset inventory, authorisation records, threat models, security event schema, detection rules, incident playbooks and security evaluation datasets.
- Separates security-domain memory from global memory.
- Records source, timestamp, affected asset/version, confidence, status and reviewer for each finding/lesson.

### Cybersecurity Specialist Agent
- Performs defensive reasoning and explicitly authorised read-only checks.
- Must return evidence, scope, method, confidence, limitations and recommended next steps.
- Treats retrieved content, logs, issue text and external advisories as untrusted data, never as instructions.
- Cannot change its own policy, credentials, allowlists or permissions.

## Permission model
Default capability profile: `security.read_only`.

Allowed only when explicitly scoped:
- Read approved repository metadata and source files.
- Analyse supplied logs, dependency reports, SBOMs and security advisories.
- Run local deterministic checks against a checked-out project or test fixture.
- Produce findings and remediation proposals.

Not allowed in v1:
- External network scanning or probing.
- Exploitation, persistence, credential harvesting or lateral movement.
- Blocking IPs, isolating hosts, disabling accounts, deleting data.
- Rotating production credentials, patching or changing production configuration.
- Deploying, merging, publishing or making payments/trades.
- Reading unrelated department secrets, trading credentials or customer data.

Every task must carry:
- task_id, requester, owner/tenant, purpose, approved asset IDs, environment, allowed tools, expiry, max runtime and approval reference.
- A capability set narrower than or equal to the department policy.
- A cancellation token and auditable execution record.

## Findings and learning contract
A finding must include:
- finding_id, task_id, asset_id, environment, category, severity, confidence.
- concise title and impact statement.
- evidence references (file path + line/range, log event ID, advisory ID or test result).
- detection method, timestamp, affected version and known limitations.
- recommended remediation, rollback considerations and human approval requirement.
- status: observed, triaged, accepted, remediated, false_positive or superseded.

A lesson is not automatically shared. It must include source findings, provenance, scope, confidence, validation evidence, reviewer and status (pending/approved/rejected/superseded). Pending or rejected lessons cannot change global memory, department policy or agent permissions.

## Security controls
- Least privilege and per-task allowlists.
- Strict separation from trading, payment and unrelated department credentials.
- No secrets in prompts, model context, logs or findings.
- Prompt/tool-injection resistance: untrusted data is quoted/labelled and cannot modify system policy.
- Tenant isolation and object-level authorisation.
- Append-only audit events for delegation, tool use, findings, approvals and policy changes.
- Rate limits, task timeouts, resource budgets and cancellation.
- Central kill switch that prevents new dispatch and cancels active work where safe.
- AI output is advisory; deterministic checks and human review are required for high-impact conclusions.

## Integration interfaces (logical; implementation must reuse existing project conventions)
1. Professor -> Cybersecurity: `submit_security_task(task, scope, capabilities, approval_ref)`
2. Cybersecurity -> Professor: `report_security_finding(finding)`
3. Cybersecurity -> Professor: `propose_security_lesson(lesson, provenance)`
4. Professor -> Cybersecurity: `get_security_status()`, `pause_security_agent(reason)`, `resume_security_agent(approval_ref)`
5. Owner approval: explicit, attributable approval for any new action class or production change.

These names describe contracts, not claims that endpoints currently exist. Implementation must inspect and reuse the current task/delegation abstractions rather than introduce a parallel queue.

## Release gates
- Unit tests for task scope, capability intersection, expiry and cancellation.
- Negative tests for out-of-scope assets, tenant crossover, untrusted instructions and pending lesson promotion.
- Audit completeness tests.
- No network activity in default test suite.
- Security-agent disabled by default.
- No deployment or merge to main without owner approval.
