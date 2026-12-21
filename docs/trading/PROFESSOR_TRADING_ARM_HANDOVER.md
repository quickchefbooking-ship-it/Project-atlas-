# THE PROFESSOR — Trading and Market Intelligence Arm

**Implementation handover / working specification**  
**Date:** 18 December 2026  
**Status:** Architecture and integration plan staged for review. No broker connection or live execution is represented as complete.

## 1. Objective

Integrate the existing TRADING project into THE PROFESSOR as a dedicated Trading and Market Intelligence arm. The central Professor coordinates research, market analysis, evidence, alerts and proposals. Broker integrations remain isolated adapters with separate credentials, permissions, data models and operational controls.

This document records the handover supplied on 18 December 2026 and defines the next safe engineering steps. It is not evidence that the broker adapters are connected.

## 2. Existing TRADING handover — preserve as supplied

The supplied handover reports the following baseline:

### Branch A — ActivTrades / MetaTrader 5 (CFD)
- Dedicated CFD Demo/Shadow integration scaffold.
- Intended for read-only account, margin, position and trading-history monitoring.
- Live execution disabled; no broker credentials configured.
- ActivTrades connectivity and live feed have not been tested.

### Branch B — Trading 212 Invest / Stocks & Shares ISA
- Existing Invest and ISA integration retained unchanged by the MT5 milestone.
- Strictly read-only API access; no order submission, modification or cancellation.
- Trading 212 CFD accounts are excluded because the Public API does not support CFD accounts.
- Separate stock/ETF analysis plan remains active, with manual entry/exit alerts as the intended workflow.

### Reported milestone
The handover identifies Git branch `main`, commit `5182309f25c1f1f6bc07d997b392e14aca470228`, with:
- 130 offline tests passed; 0 failed.
- Workspace typecheck passed.
- API production build passed.
- Web production build passed.
- Clean Git working tree reported by Replit Agent.

These checks are recorded as **reported by the supplied handover**, not independently re-run in this repository.

### Background monitoring
- Server-side monitoring architecture reported as implemented and committed separately.
- Worker disabled by default; explicit enablement required.
- Email delivery mock-only.
- Trading 212 excluded from continuous polling.
- Live market-data credentials and always-on hosting not configured.

### Outstanding milestones
1. Establish an owner-controlled Windows MT5 Demo terminal.
2. Confirm ActivTrades contracting entity and regulatory status before funding.
3. Establish a secure read-only Investor login for Demo telemetry.
4. Build and test local MT5-to-TRADING shadow bridge.
5. Verify account, positions, margin and history against Demo.
6. Test stale-data detection, ownership isolation and position reconciliation.
7. Run sustained shadow monitoring.
8. Evaluate automated Demo execution separately, only with explicit approval.
9. Require separate risk, security and operational approval before considering live execution.

## 3. Integration map inside THE PROFESSOR

Treat the following as three independent provider adapters under one central Trading and Market Intelligence coordinator:

| Adapter | Intended scope | Current boundary |
|---|---|---|
| ActivTrades / MT5 | CFD Demo/Shadow telemetry | Not connected or tested; no live execution |
| Trading 212 | Invest / Stocks & Shares ISA | Read-only; no CFD workaround; manual alerts |
| Crypto.com Agent Trading skill | Initially account/portfolio and market-data visibility | Not installed or connected in this repository; read-only first |

Do not merge account identities, credentials, permissions, balances or order histories across providers. The central Professor may produce a consolidated *analysis view*, but every datum must retain its provider, account scope, timestamp and freshness metadata.

## 4. Crypto.com integration — staged approach

Official source identified by the project owner:
- Repository: https://github.com/crypto-com/crypto-agent-trading
- Skill directory: `crypto-com-app`
- Upstream installation command supplied for the runtime environment:

```bash
npx skills add crypto-com/crypto-agent-trading/crypto-com-app -g -y
```

Important: this command must run in the actual agent/backend runtime shell that hosts the skill. A GitHub contents/API operation, an iPhone browser, or merely committing a copy of the command does not install or execute the skill.

### Stage C0 — source and supply-chain review (not yet completed)
Before installing or invoking upstream code:
- Inspect the exact `crypto-com-app` skill instructions, package metadata, install scripts, dependencies, tool names, permission model and network destinations.
- Pin a reviewed upstream commit or release; do not silently track a moving branch.
- Identify any telemetry, logging, update or package-install behaviour.
- Confirm which Crypto.com Agent Key scopes are required for read-only access.
- Record the reviewed upstream version and hashes in the implementation PR.
- Reject unexpected permission escalation, withdrawal/transfer scope, opaque binary execution or unreviewed external scripts.

### Stage C1 — secure read-only adapter
- Add a provider-specific adapter; do not couple Crypto.com logic into MT5 or Trading 212 code.
- Start with the narrowest available read-only permissions: account identity, balances/portfolio and market information only.
- Do not request or enable order placement, withdrawals, transfers or account administration.
- Keep credentials server-side in an approved secret manager/runtime environment variable. Never put API keys in source, commits, issues, PR text, logs, screenshots or chat.
- Redact credentials from all exceptions and telemetry.
- Validate response schemas, numeric ranges, asset identifiers and timestamps.
- Apply bounded timeouts, rate limits, retry rules and stale-data detection.
- Label provider/account provenance on every record.

### Stage C2 — read-only verification
Use mocks first, then a controlled read-only account round-trip if the owner supplies credentials through the secure runtime channel:
- Confirm expected account identity without exposing sensitive identifiers.
- Read balances and portfolio data.
- Read a market quote or market metadata.
- Verify timestamps, currency/asset units and precision.
- Test revoked/invalid key, insufficient scope, timeout, rate limit, malformed payload and stale response.
- Verify logs contain no secrets.
- Verify tenant/owner isolation and that no order/transfer/withdrawal endpoint is called.

No order is to be placed as part of this milestone.

## 5. Sole-owner approval and execution boundary

The project owner is the only final approval authority. The Professor, specialist arms, technical reviewers, background workers and other agents may research, analyse, draft, test and stage proposals. They may not approve their own privileged actions.

For any future order proposal, approval must be bound to the exact immutable action:
- Provider and account.
- Symbol/asset and market.
- Buy/sell side.
- Order type and quantity/notional.
- Limit/stop price and time-in-force where applicable.
- Estimated total, fees and relevant risk disclosures.
- Request hash, code/config version and expiry.

Approval must be authenticated, one-time, time-limited, replay-resistant and invalidated if any bound parameter changes. Reject missing, expired, revoked, mismatched, reused or ambiguous approval. Fail closed.

A weekly volume cap, manual-confirmation setting or emergency kill switch is an additional safeguard; none substitutes for the owner's explicit approval. No agent may grant itself permission.

## 6. Cross-provider data and analysis rules

- Store raw provider observations separately from derived analysis.
- Include `provider`, non-secret account reference, `observed_at`, `received_at`, currency/unit, freshness and source identifiers.
- Never infer a position or balance when a provider response is missing.
- Distinguish unavailable, stale, zero and unknown values.
- Reconcile positions only within the same provider and account.
- Keep CFD margin/leverage risk distinct from spot/portfolio exposure.
- Preserve Trading 212's manual stock/ETF entry/exit alert workflow.
- Do not use unofficial Trading 212 CFD API workarounds.
- Do not imply that one provider's credentials authorize another provider.

## 7. Delivery sequence

1. **Inventory and review:** locate the TRADING project source and verify its actual repository/branch/commit. Do not assume the handover's commit belongs to this Atlas repository.
2. **Source review:** inspect the Crypto.com skill and pin the upstream version.
3. **Architecture contract:** define provider adapter interfaces and provenance/freshness contracts.
4. **Read-only Crypto.com adapter:** implement behind a disabled-by-default feature flag.
5. **Tests:** mocks, schema validation, redaction, tenancy, idempotency, stale-data and no-write assertions.
6. **Shadow integration:** feed read-only observations into Professor's Trading arm; no orders.
7. **Review:** publish a draft PR with exact changed files, test evidence, limitations and security review.
8. **Owner decision:** do not merge, deploy, enable credentials, or enable execution without the owner's separate explicit approval.

## 8. Mandatory restrictions

- No live orders without explicit owner approval.
- No deposits, withdrawals or transfers.
- No live credentials in source code or development scaffolds.
- No unofficial Trading 212 CFD API workarounds.
- No paid hosting, paid AI services or deployment without approval.
- Keep ActivTrades/MT5 CFD, Trading 212 Invest/ISA and Crypto.com adapters separate.
- Keep Crypto.com order capability disabled even if upstream skill exposes it.
- Never claim an integration is installed, connected or tested until a real runtime read-only round-trip is evidenced.

## 9. Current status and definition of done

| Workstream | Status |
|---|---|
| TRADING handover received | Complete |
| Handover details recorded in this specification | Complete |
| Existing provider connectivity independently verified | Not done |
| Crypto.com upstream skill inspected/pinned | Not done |
| Crypto.com runtime installation | Not done |
| Crypto.com read-only connection test | Not done |
| Unified Professor adapter implementation | Not done |
| Live trading | Not approved |

This milestone is complete only when:
- The correct TRADING source repository and commit are verified.
- Crypto.com upstream source is reviewed and pinned.
- Credentials are stored only in the secure runtime.
- Read-only account/market round-trip succeeds with redacted logs.
- Automated tests prove no order, transfer or withdrawal can be invoked.
- All three provider boundaries and owner approval gates are tested.
- CI passes on the exact proposed commit.
- The draft PR is reviewed; it remains unmerged and undeployed pending owner approval.

**No live trading readiness is claimed by this document.**
