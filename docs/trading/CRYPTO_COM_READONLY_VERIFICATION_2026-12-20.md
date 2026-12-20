# Crypto.com Read-only Integration — Verification Addendum

**Updated:** 20 December 2026  
**Applies to:** PR #145, branch `professor/trading-arm-handover-crypto-readonly-2026-12-18`  
**Purpose:** Supersedes earlier draft status wording where it says the upstream source review or CI verification has not yet been completed.

## Verified source review

The `crypto-com-app` skill was reviewed against upstream repository commit `92e80c5527312d0acdf769f16511ba3c6db1f2fe`. The skill is not read-only overall: it includes trade quotes/confirmations, cash-management and withdrawal paths, and API-key revocation. Its shared helper supports both GET and POST, so exposing the complete skill would violate the Professor's read-only requirement.

The initial Professor adapter allowlist is limited to these five operations:
- Fiat balances.
- Crypto balances.
- Combined balances.
- One validated token balance.
- Coin discovery search with internally serialized, fixed query parameters.

The source review identified the approved balance and coin-search command paths as GET-based. The account key-revocation command is excluded; it is a POST. All trading, quote, withdrawal, transfer, deposit-email, key-administration and unrecognised commands remain prohibited.

## Verified implementation and CI evidence

At commit `1f29f49eb949d93424ee28c300fae968fbda1b8f` (boundary-only test milestone):
- The adapter is disabled by default.
- The public operation enum is a closed five-operation allowlist.
- Unsupported balance scopes and malformed symbols/search inputs are rejected.
- Trading, withdrawal, transfer and key-revocation methods are denied without calling the runner.
- Malformed runner responses fail closed.
- Runner exceptions are sanitized.
- A GitHub Actions workflow completed successfully on 20 December 2026.
- Exact workflow run: `50502968526`.
- Exact job: `155830177285`.
- Test result from the job log: **17 passed in 0.08s**.

This CI run validates the Python boundary and mocked runner behaviour only. It does not install the upstream skill, invoke Crypto.com, validate API credentials, or prove a live read-only round-trip.

## Still outstanding

1. Implement and review the concrete runtime runner with fixed command-to-argument mapping, `shell=False`, immutable upstream path verification, minimal environment, secret-store retrieval, timeout/output limits and strict JSON parsing.
2. Add subprocess-level tests proving every unapproved command is rejected before process creation and that secrets cannot leak through output or exceptions.
3. Confirm the actual deployment runtime and available secure secret manager. No credential may be placed in GitHub source, commits, PR text, chat or logs.
4. Install the pinned skill only in that approved runtime, then perform a controlled read-only round-trip after separate owner approval.
5. Update the handover/security-review status tables after each verified milestone.

## Current safety status

No Crypto.com credential is configured by this work. No connection, order, trade, deposit, withdrawal, transfer, key revocation, merge or deployment has occurred. PR #145 remains draft and unmerged. The owner remains the sole approval authority.
