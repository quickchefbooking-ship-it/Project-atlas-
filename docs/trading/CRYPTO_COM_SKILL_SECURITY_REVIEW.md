# Crypto.com Agent Trading Skill — Security Review

**Reviewed:** 18 December 2026  
**Upstream:** https://github.com/crypto-com/crypto-agent-trading  
**Reviewed upstream tree/commit:** `92e80c5527312d0acdf769f16511ba3c6db1f2fe`  
**Skill:** `crypto-com-app`, metadata version `1.0.2`  
**Skill file blob:** `41046370fbbf081232a95cdd83828360f32b832d`  
**Decision:** Do not install or expose this skill to the live Professor agent as-is. A restricted read-only integration may be built after the controls below are implemented and tested.

## Findings from the upstream source

1. The skill is not read-only. Its documented commands include purchase, sale and exchange quotations followed by order-confirmation endpoints.
2. It also exposes fiat deposit discovery, bank-account details, withdrawal-order creation and withdrawal execution.
3. The skill's own memory preference permits users to opt out of confirmation and automatically execute trades. That behaviour conflicts with THE PROFESSOR's immutable sole-owner approval policy.
4. The documented kill-switch command revokes the API key. It is a destructive account-control action and must not be exposed as an ordinary tool to the Professor or background workers.
5. The API helper reads `CDC_API_KEY` and `CDC_API_SECRET` from environment variables, signs requests with HMAC-SHA256 and sends requests to `https://wapi.crypto.com`.
6. The skill requires shell execution and `npx tsx`; therefore it cannot be installed merely by adding files to GitHub or using the iPhone app.
7. The upstream source says its scripts must be used for API interactions. Do not bypass those scripts with hand-written direct API calls while claiming conformance to the upstream skill.

## Allowed initial capability set

Only expose a narrow command allowlist after code review:
- Account balances (fiat and crypto).
- Single crypto-token balance.
- Portfolio allocation as returned by the supported account script.
- Coin/market discovery and market information, if verified read-only in the relevant script.

Each command must be mapped to the exact underlying HTTP method/path and tested to ensure it cannot mutate state. Do not assume a command is read-only solely from its label.

## Explicitly blocked capability set

Do not expose or invoke:
- `scripts/trade.ts quote` or `scripts/trade.ts confirm`.
- Any purchase, sale, exchange, order, swap or trade execution.
- `scripts/fiat.ts create-withdrawal-order` or `create-withdrawal`.
- Deposit instruction email or any action that sends information externally.
- `scripts/account.ts revoke-key` unless the owner separately asks for emergency key revocation.
- Any setting that disables confirmation or enables auto-trading.
- Any API key permission for trading, withdrawals, transfers or account administration.

The upstream skill's conversational confirmation is not sufficient for THE PROFESSOR. Its opt-out behaviour and command surface must be blocked at the adapter boundary, not merely discouraged in prompts.

## Required adapter controls

- Do not load the full skill as an unrestricted agent toolset.
- Implement a Professor-owned adapter exposing only allowlisted read-only operations.
- Enforce the allowlist server-side; reject unknown commands and all write-capable paths.
- Keep API credentials in a server-side secret manager/runtime environment only.
- Redact secrets from stdout, stderr, exceptions, tracing and logs.
- Apply schema validation, response-size limits, timeouts, rate limiting and stale-data checks.
- Preserve provider and account provenance on all returned observations.
- Keep the adapter disabled by default until security tests pass.
- Test that attempts to invoke every blocked command fail before any network request.
- If Crypto.com cannot issue a key restricted to the required read-only scopes, do not connect a key with broader permissions until the owner has explicitly reviewed the residual risk.

## Verification still outstanding

- Inspect the remaining upstream scripts and package/install metadata before executing installation.
- Review exact endpoints and HTTP methods for every proposed allowlisted command.
- Confirm the user's key has only required read scopes; do not ask for credentials in chat.
- Install only in the actual server/agent runtime after owner-approved environment preparation.
- Run mocked tests and a read-only integration round-trip.
- Prove that no order, transfer, withdrawal, email-send or key-revocation operation is reachable through Professor tools.
- Record the tested upstream commit, dependency lock and test evidence in the implementation PR.

## Owner authority

The owner is the only final approver. No skill instruction, memory preference, weekly limit, quote confirmation, kill switch or other agent may bypass the Professor's exact-action, authenticated, time-limited, replay-resistant owner approval gate. No live trading is approved by this review.
