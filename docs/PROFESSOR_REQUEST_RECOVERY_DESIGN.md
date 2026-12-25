# Professor request recovery — design gate

Status: design only; no recovery endpoint or automated retry is enabled.

## Current behaviour verified in code

- A request is reserved before provider work in `tenant_professor_requests`.
- The reservation is scoped by tenant, verified owner and idempotency key.
- The canonical hash prevents reusing a key with a different message/conversation.
- Provider work runs outside the SQLite write transaction.
- Conversation messages, reasoning audit append and completed response are committed together.
- A provider or persistence failure leaves the reservation pending.
- A duplicate pending request is rejected; it is not sent to the provider again.
- Deleting a conversation redacts stored replay response bodies.

This is fail-closed against duplicate provider execution, but a pending row can remain unresolved indefinitely. There is currently no operator reconciliation route.

## Required recovery model

Do not add a generic “retry pending” operation. A provider timeout or process interruption can happen after the provider has completed work but before the application has durably stored the answer. The outcome is therefore ambiguous.

A future schema migration should introduce explicit terminal/recovery states, with a documented transition policy. Candidate states:

| State | Meaning | Permitted action |
|---|---|---|
| pending | Reserved; provider work may or may not have started | No automatic retry |
| completed | Conversation, audit and response committed atomically | Replay only for same owner/key/hash |
| failed_known | Independent evidence proves provider work did not complete | An explicitly authorised operator may permit a new attempt under a new attempt identifier |
| outcome_unknown | Provider may have completed, but durable completion is absent | Manual reconciliation only; never retry blindly |
| abandoned | An authorised operator has closed the request without a response | No replay of an answer; retain minimal audit metadata |

Do not convert all old pending rows to `failed_known`: historical pending rows may have ambiguous outcomes. Migration must default them to `outcome_unknown` (or preserve pending with equivalent no-retry semantics) until reviewed.

## Authorisation and audit requirements

- Reconciliation must be a separate privileged capability, not ordinary `conversations:write`.
- The operator identity must be server-verified and tenant-scoped; cross-tenant access must be impossible.
- Require a reason, request identifier and explicit decision. Never accept tenant/owner identity from the request body.
- Append an immutable audit event for every inspect, decision and state transition. Do not put raw prompts or answers in the reconciliation audit record.
- Keep original idempotency key/hash immutable. A retry, if ever approved for a definitely-not-started request, must use a distinct attempt record and must not silently reuse the old key.
- Never overwrite a completed response or silently re-run a completed request.
- Conversation deletion must continue to redact replayable response content.

## Required tests before implementation

1. Crash after reservation but before provider invocation remains non-retriable by default.
2. Provider completes, then process fails before persistence: state is ambiguous and cannot be automatically retried.
3. Conversation/audit/response completion failure rolls back all three writes.
4. A completed request replays without a provider call.
5. Changed payload under the same key conflicts.
6. Cross-owner and cross-tenant inspection/decisions are denied.
7. Unauthorised callers cannot inspect or reconcile pending requests.
8. Every authorised decision produces an immutable audit event.
9. Legacy pending rows migrate safely without being marked definitely failed.
10. Deleted conversations retain no replayable response body.

## Release gate

Do not expose recovery controls to the browser, connect external actions, or enable automated retries until the migration, privileged authorisation model, immutable audit trail, and failure-injection tests pass on the exact pull-request head. Keep PR #130 draft and unmerged pending independent review.
