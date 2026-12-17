# THE PROFESSOR: sole-owner approval and authority policy

**Status:** Proposed architecture requirement; draft implementation policy only.
**Authority:** The project owner is the sole final approval authority.

## 1. Single approval authority

All final approvals for THE PROFESSOR and every AtlasOnePro specialist arm belong exclusively to the authenticated project owner. No other person, administrator, reviewer, employee, specialist arm, model, worker or service may grant final approval or override a refusal.

This rule applies across the mainframe and all arms, including:
- code changes that alter protected capabilities, security policy or production behaviour;
- production releases, deployments, migrations and configuration changes;
- payments, subscriptions that move money, refunds and financial commitments;
- live trading, broker orders, transfers and other movement of funds;
- public publishing, outbound external communications and legal or contractual commitments;
- identity, access, permission, credential and account-security changes;
- memory governance changes that alter the owner's durable project memory or approval authority.

## 2. What the Professor and team may do without approval

Within explicitly granted non-privileged permissions, the Professor and specialist services may independently:
- research, analyse, reason, compare and make recommendations;
- draft plans, messages, code and configuration proposals;
- create isolated development branches and draft pull requests;
- run permitted tests and security checks;
- prepare previews and stage reversible work;
- identify risks, challenge proposals and provide technical review;
- record evidence and propose learning candidates.

These activities do not constitute final approval and must not trigger a protected external action.

## 3. Review is not approval

Technical reviewers, security checks, CI workflows and specialist arms may report pass/fail results or recommend acceptance. Their findings are evidence only. They cannot approve a change, authorise execution, promote a proposal, or substitute for the project owner's decision.

A green CI result is not owner approval. A draft pull request is not owner approval. A model-generated recommendation is not owner approval.

## 4. Required approval record

Before any protected action, the system must obtain and verify an authenticated approval from the project owner. The immutable approval record must bind at least:
- verified owner identity and tenant/project scope;
- exact action type and target;
- exact parameters and material consequences;
- proposal, code commit, data version or configuration digest as applicable;
- evidence and validation results presented to the owner;
- approval decision, timestamp, expiry and unique approval identifier.

Any change to the action, target, parameters, commit, data version or relevant evidence invalidates the approval and requires a new owner decision. Approval must be single-purpose, time-bounded, replay-resistant and auditable. Missing, ambiguous, expired, mismatched or revoked approval fails closed.

## 5. Refusal and emergency stop

The owner's refusal must block the action. No retry, alternative route, delegated reviewer, background worker or specialist arm may bypass it. The owner must be able to stop pending privileged work. Cancellation and refusal must be recorded and must not be silently reinterpreted as approval.

## 6. Implementation constraints

- Derive authority from a verified server-side identity, never a client-supplied owner flag or request field.
- Enforce the same owner authority in every API, worker, scheduler, plugin adapter and specialist arm.
- Do not rely on UI hiding or prompt instructions as an authorization control.
- Do not allow the Professor to create, elevate, edit or revoke its own approval authority.
- Keep execution disabled until the approval service and all enforcement points have been implemented and tested.
- Preserve tenant isolation, idempotency, append-only audit history and least privilege.

## 7. Mandatory acceptance tests

A release must prove that:
1. Only the configured authenticated project owner can approve a protected action.
2. Another tenant member, administrator, technical reviewer, model or service cannot approve it.
3. Client-supplied identity or owner fields cannot elevate authority.
4. Approval for one action cannot authorize a different action or target.
5. Any changed parameter, commit SHA, data version or digest invalidates approval.
6. Expired, replayed, revoked, missing or ambiguous approvals are rejected.
7. Owner refusal and cancellation block all execution paths, including retries and workers.
8. Every specialist arm uses the same central approval policy.
9. Approval and execution outcomes are linked by immutable audit references.
10. CI success and independent technical review never count as owner approval.

## 8. Relationship to existing review systems

Existing independent-review mechanisms may continue to provide technical quality assurance, evidence checks and recommendations. They must not retain final approval authority over owner-controlled actions. Existing lesson and memory workflows must be reconciled with this policy before runtime promotion is enabled. No existing approval path should be weakened or silently repurposed; implementation must be reviewed against its actual callers and authorization scopes.

## Acceptance statement

THE PROFESSOR may think, learn, prepare, build and recommend within its granted boundaries. **Only the authenticated project owner may give final approval for protected actions.** If that approval is absent or does not match the exact action, nothing executes.
