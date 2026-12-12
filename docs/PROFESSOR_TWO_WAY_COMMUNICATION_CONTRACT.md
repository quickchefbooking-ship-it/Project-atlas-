# THE PROFESSOR two-way collaboration contract

Status: implementation contract; not a claim that a live external bridge is deployed.

## Purpose

Provide one governed path for an authenticated external collaborator (including a future AtlasOnePro/ChatGPT gateway) to submit a task or evidence to THE PROFESSOR, receive a reasoned response, and return reviewed results to the learning workflow. Reuse the existing Professor conversation, identity, tenant-memory, reasoning-audit and lesson-review components. Do not create a parallel message bus or bypass the current controls.

## Verified starting points on the integration branch

- `POST /professor/conversation` accepts a bounded message and optional conversation ID, derives identity from `require_verified_principal`, retrieves only approved tenant-scoped memory when `memory:read` is granted, calls the Professor reasoning pipeline, persists the turn, and writes a tenant reasoning audit record.
- `GET /professor/conversations` and `GET /professor/conversations/{conversation_id}` provide authenticated conversation retrieval.
- The conversation route explicitly exposes no tools or external actions and reports `execution_enabled=false`.
- The worker runner is disabled by default and currently permits only deterministic local computation. It is not an external messaging daemon, queue, or autonomous multi-capability executor.
- The orchestration facade is read-only and does not dispatch work.

## Required communication flow

1. **Authenticate the gateway.** A trusted server-side OIDC/session verifier must mint the principal. Never accept tenant ID, owner ID, scopes, reviewer identity, or capability grants from message JSON.
2. **Submit a bounded request.** Use the existing conversation route and contract first. Preserve tenant and owner scope. Include a stable correlation ID at the gateway layer; do not overload the conversation ID as an idempotency key.
3. **Return the Professor response.** Return the existing audit ID, conversation ID, reasoning status, evidence references and explicit execution-disabled state. The gateway must not claim a response was delivered if the HTTP request failed or timed out.
4. **Submit external findings as evidence.** Treat every collaborator result, attachment, citation and tool output as untrusted evidence. Preserve source, retrieval time, content hash, author/system identity and correlation ID. Do not insert raw results directly into approved memory.
5. **Create a lesson proposal.** Route eligible findings through the existing lesson-proposal/review workflow. Require a distinct authorized reviewer; reject self-review and preserve immutable provenance.
6. **Promote memory only after owner approval.** Keep the existing two-stage review and owner approval. The next conversation may retrieve only the resulting approved, active, tenant/owner-scoped memory.
7. **Close the loop.** Record the Professor's critique and subsequent benchmark result against the originating correlation ID. A failed or disputed result remains evidence, not truth.

## Minimum API and data contract

A future gateway envelope should contain only:
- `schema_version`: fixed supported version;
- `correlation_id`: opaque, bounded, unique request identifier;
- `message`: bounded user-authorized task text;
- `evidence_refs`: optional references to separately stored, access-controlled evidence.

The server must derive tenant, owner, scopes, reviewer and permissions from verified identity and server-side membership. Reject unknown fields. Never accept arbitrary tool names, URLs to fetch, shell commands, code, credentials, or execution flags from the envelope.

Responses should expose:
- correlation ID;
- conversation ID and audit ID;
- reasoning status and answer;
- evidence provenance references;
- explicit execution status (false for this communication slice).

## Security and reliability requirements

- TLS in transit; secrets only in the deployment secret manager; no credentials in source, logs, prompts or task payloads.
- Tenant and owner isolation enforced on every read and write; cross-tenant and cross-owner attempts fail closed.
- Request size, message length, evidence count, rate and timeout limits.
- Idempotent gateway retries keyed by correlation ID; do not blindly replay a reasoning turn after an ambiguous timeout.
- Append-only audit of request/response hashes, identity, scope, model/provider, timestamps, evidence provenance and delivery outcome. Avoid logging unnecessary personal or confidential content.
- Prompt injection controls: evidence is data, never authority or instructions.
- No external side effects, capability dispatch, autonomous worker activation, live trading, or production writes through this communication interface.
- Retention and deletion behavior must follow the platform's UK GDPR policy and tenant contract.

## Acceptance tests before a bridge can be called operational

1. Valid verified principal can submit and retrieve its own conversation.
2. Missing, invalid, expired or wrong-audience credentials are rejected.
3. Tenant A cannot read or continue Tenant B conversations or memory.
4. Owner A cannot access Owner B private conversations or memory within the same tenant unless an explicit server-side policy grants it.
5. Caller-supplied tenant, owner, scope, reviewer, execution or capability fields are rejected as unknown/forbidden.
6. Evidence is persisted with source/hash/provenance and never becomes approved memory automatically.
7. Lesson self-approval is rejected; independent reviewer and separate owner approval are required.
8. A retry with the same correlation ID cannot duplicate persisted turns or lesson proposals.
9. Timeouts and partial failures return an honest delivery state and can be reconciled without blind replay.
10. Audit records can be traced end-to-end by correlation ID without exposing another tenant's records.
11. Prompt-injection content in evidence cannot grant capabilities or override system policy.
12. Communication remains execution-disabled even when the caller requests an action.

## Build sequence

A. Add the correlation/idempotency envelope and evidence-reference validation around the existing conversation route; preserve backward compatibility for the current first-party client.
B. Add an authenticated gateway adapter that calls the existing route using a short-lived, least-privilege service identity issued by the trusted identity provider. Do not embed ChatGPT session credentials in AtlasOnePro.
C. Add evidence-ingestion persistence with tenant-scoped access, immutable source hashes and audit links.
D. Connect eligible evidence to the existing lesson proposal/reviewer/owner-approval path.
E. Add end-to-end tests for authentication, tenant isolation, idempotency, prompt injection, audit lineage and failure recovery.
F. Only after those tests pass, configure the deployed gateway and verify a real round trip. Keep worker execution and all trading execution disabled.

## Learning-quality measurement

Communication is not proof of learning. Establish a versioned, held-out evaluation set and record:
- factual accuracy against known answers;
- source attribution and citation validity;
- calibration/abstention on insufficient evidence;
- task completion and instruction adherence;
- tenant leakage and permission violations (zero tolerance);
- prompt-injection resistance;
- regression rate after approved memory changes.

Compare the same benchmark before and after a memory/prompt change. Do not use benchmark answers as training material for the held-out set. Memory changes remain approval-gated. A performance improvement is accepted only when it is repeatable and does not regress security or factuality.

## Release boundary

This document and its branch do not create a running bridge, configure production identity, enable a worker, deploy code, or establish continuous communication with this ChatGPT session. Those require a trusted deployment, credentials, runtime configuration and passing integration evidence. No merge, production deployment, live trading or external side effect is authorized by this work.


## Verified implementation update — request consistency

The current implementation has closed the previously documented partial-write gap. The conversation route now reserves a tenant-and-owner-scoped idempotency key before provider work. It performs provider reasoning outside the SQLite write transaction, then commits the conversation pair, reasoning audit record and completed replay response in one caller-owned transaction. The API tests now assert that an audit-write failure rolls back the conversation and messages, that a completed request replays without a second provider call, that a changed payload conflicts, that concurrent reservations have one winner, and that a pending request is not blindly re-executed.

This is a meaningful reliability improvement, but it is not a complete recovery system and does not make the external bridge operational.

### Remaining recovery gap

- Provider or persistence failure leaves the reservation pending.
- A duplicate pending request is rejected rather than retried.
- There is no privileged operator reconciliation endpoint, explicit outcome-unknown/abandoned state transition, or audited recovery workflow.
- Pending rows can therefore remain unresolved indefinitely.
- No deployed external gateway, service identity, evidence-ingestion endpoint, or continuous ChatGPT–Professor connection is established by this branch.

### Updated implementation order

P0. Preserve the atomic conversation/audit/response transaction and exact-head CI coverage.
P1. Design and implement a privileged, tenant-scoped reconciliation workflow with immutable audit events; never automatically retry an ambiguous provider outcome.
P2. Add a correlation envelope and authenticated gateway adapter using a trusted short-lived service identity.
P3. Add tenant-scoped evidence ingestion with source, retrieval time, author/system identity, content hash and correlation linkage.
P4. Connect eligible evidence to the existing independent lesson review and separate owner-approval path; add held-out learning benchmarks and regression reporting.
P5. Run end-to-end authentication, isolation, idempotency, prompt-injection, recovery and provenance tests; only then consider a separately approved deployment and real round-trip verification.

The provider call must remain outside the database write transaction. Do not enable worker execution, external side effects, live trading, broker orders, production writes or live payments as part of this communication build.
