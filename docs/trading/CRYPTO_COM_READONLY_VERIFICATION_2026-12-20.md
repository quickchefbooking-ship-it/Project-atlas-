# Crypto.com Read-only Integration — Verification Addendum

**Updated:** 21 December 2026  
**Applies to:** PR #145, branch `professor/trading-arm-handover-crypto-readonly-2026-12-18`  
**Purpose:** Record verified source review, adapter/runner controls and CI evidence. This document distinguishes local test evidence from production readiness.

## Verified source review

The `crypto-com-app` skill was reviewed against upstream repository commit `92e80c5527312d0acdf769f16511ba3c6db1f2fe`. The skill is not read-only overall: it includes trade quotes/confirmations, cash-management and withdrawal paths, and API-key revocation. Its shared helper supports both GET and POST, so exposing the complete skill would violate the Professor's read-only requirement.

The initial Professor adapter allowlist is limited to these five operations:
- Fiat balances.
- Crypto balances.
- Combined balances.
- One validated token balance.
- Coin discovery search with internally serialized, fixed query parameters.

The approved balance and coin-search command paths are GET-based. The account key-revocation command is excluded; it is a POST. All trading, quote, withdrawal, transfer, deposit-email, key-administration and unrecognised commands remain prohibited.

## Verified implementation and CI evidence

The adapter and concrete subprocess runner are implemented in the PR branch:
- Adapter disabled by default, with a closed five-operation allowlist.
- Unsupported scopes, malformed symbols and invalid search input rejected.
- Trading, withdrawal, transfer and key-revocation methods denied without invoking the runner.
- Fixed command/argument mapping; no shell execution (`shell=False`).
- Exact upstream commit pin and SHA-256 manifest verification for the two permitted scripts.
- Secrets retrieved only through an injected `SecretStore` interface; no credentials committed.
- Bounded process timeout and output, strict UTF-8/JSON/envelope validation, sanitized errors.
- Credential strings found in command output are rejected.

CI evidence:
- Boundary-only run `50502968526`: **17 passed in 0.08s**.
- Expanded runner run `50692824233`, job `156423780635`: **26 passed in 0.28s**.
- Latest run `50692920174`, job `156424092238`, on PR head `92c5d5f66d921ef53e104e1176523ea962abfa62`: **27 passed in 0.33s**.
- Latest run completed successfully on 21 December 2026 (UTC).

These are CI tests using local fixture scripts and a fake secret store. They do not install the upstream skill, invoke Crypto.com, validate real API credentials, or prove a live read-only round-trip.

## Remaining production-readiness work

1. Identify and approve the actual Professor backend runtime and deployment target.
2. Install the pinned skill at the reviewed commit in that runtime; confirm the TypeScript runner executable is preinstalled.
3. Generate and independently verify SHA-256 hashes for `scripts/account.ts` and `scripts/coins.ts` from that exact installation, then configure the manifest.
4. Implement the production `SecretStore` against the runtime's real secret manager. Never place credentials in GitHub source, commits, PR text, chat or logs.
5. Wire the adapter into the backend with tenant isolation, provider provenance, freshness/staleness, rate limits and redacted audit logs.
6. Run integration and failure-mode tests. Only then, and after separate owner approval, perform a controlled read-only Crypto.com round-trip.

## Current safety status

No Crypto.com credential is configured by this work. No live connection, order, trade, deposit, withdrawal, transfer, key revocation, merge or deployment has occurred. PR #145 remains draft and unmerged. The adapter remains disabled by default. The owner remains the sole approval authority.
