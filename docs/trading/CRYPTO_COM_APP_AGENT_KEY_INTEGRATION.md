# Crypto.com App Agent Key — Professor Integration Contract

**Status:** Non-live implementation contract; credentials and execution disabled  
**Date:** 21 December 2026  
**Target:** Crypto.com App (not Crypto.com Exchange)  
**Upstream skill:** `crypto-com/crypto-agent-trading`  
**Pinned upstream revision:** `92e80c5527312d0acdf769f16511ba3c6db1f2fe`  
**Official App skill path:** `crypto-com-app/SKILL.md`

## 1. Correct provider boundary

This document supersedes the Crypto.com Exchange-specific assumptions in the earlier generic execution proposal for this provider. The user's selected venue is the **Crypto.com App Agent Key** integration. Do not use Exchange v1 endpoints, Exchange API credentials, Exchange order symbols, Exchange WebSocket order streams, or Exchange-specific order lifecycle semantics for this connector.

Crypto.com describes Agent Key as an App-generated credential with configurable permissions, expiry, and a weekly trading budget. The documented controls include toggles for trade execution and market-data/insights; portfolio balance access is always enabled. The App's Agent Key management screen allows the owner to inspect, edit, regenerate, and revoke the key. The official Crypto.com App skill uses `CDC_API_KEY` and `CDC_API_SECRET` against `https://wapi.crypto.com`.

## 2. Supported workflow from the pinned official skill

All API interaction MUST use the official Crypto.com App TypeScript scripts. Do not reimplement the API with raw HTTP, curl, Python requests, or a generic Exchange SDK. The scripts handle authentication/signing and response shaping.

| Capability | Official script operation | Professor policy |
|---|---|---|
| Fiat balances | `account.ts balances fiat` | Allow after owner connects key |
| Crypto balances | `account.ts balances crypto` | Allow after owner connects key |
| All balances | `account.ts balances all` | Allow after owner connects key |
| Single crypto balance | `account.ts balance SYMBOL` | Allow after symbol validation |
| Coin discovery | `coins.ts search JSON` | Allow; public/read-style data |
| Weekly trading budget | `account.ts trading-limit` | Allow; read-only |
| Resolve funded source wallet | `account.ts resolve-source purchase|sale|exchange` | Allow; read-only |
| Quote purchase | `trade.ts quote purchase JSON` | Allow only after user asks for a specific quote |
| Quote sale | `trade.ts quote sale JSON` | Allow only after user asks for a specific quote |
| Quote crypto exchange | `trade.ts quote exchange JSON` | Allow only after user asks for a specific quote |
| Confirm quoted trade | `trade.ts confirm TYPE QUOTATION_ID` | Blocked by default; separate explicit approval for that exact quote |
| Trade history | `trade.ts history` | Allow after owner connects key |
| Revoke key | `account.ts revoke-key` | Not exposed to the Professor; owner revokes in Crypto.com App |
| Cash deposit/withdrawal/bank operations | `fiat.ts` commands | Prohibited in this integration |

The official App skill's trade model is **quotation → confirmation → execution**. Purchase is fiat-to-crypto, sale is crypto-to-fiat, and exchange is crypto-to-crypto. The quotation returns an ID, amounts, and a countdown. The confirmation command submits the order using that quotation ID. Quotes expire; expired or reused quotations must be rejected and re-quoted.

## 3. Non-negotiable execution controls

1. The integration defaults to **DISABLED**. No API call or trade can occur merely because code is deployed.
2. Trade confirmation must always be required. Do not implement the upstream skill's optional confirmation opt-out.
3. A strategy signal is never an execution approval.
4. Before quote creation, validate trade type, source and destination currencies, amount format, positive amount, supported asset, and account trading budget.
5. Display the full quote details to the owner: source amount/currency, destination amount/currency, quote expiry/countdown, and any available fees/rate information.
6. Confirmation must bind to the exact quotation ID, exact trade type, exact source/destination and quoted amounts, user/session, and expiry. A generic "yes" from another context cannot approve it.
7. No confirmation after expiry. Never reuse a quotation ID.
8. The confirm operation is reachable only through a dedicated execution gateway, never from the strategy engine, public API, browser, mobile client, or orchestration prompt.
9. Use a durable one-time approval record and idempotency guard so retries cannot create duplicate orders. If the response is uncertain, check trade history/status before any retry; do not blindly repeat confirmation.
10. Enforce the Agent Key's weekly trading budget and owner-configured internal caps. Do not assume the Agent Key budget replaces portfolio, concentration, loss, or per-trade risk controls.
11. No withdrawals, deposits, bank-account discovery, bank instructions, fiat movement, transfers, or API-key revocation commands are permitted through the Professor.
12. Never log or return API credentials, secret material, raw environment, or unfiltered subprocess stderr.

## 4. Credential and key setup

- Owner creates the Agent Key directly in the Crypto.com App: **More → Agent Key**.
- Owner chooses expiry and permissions. For initial connection, keep **Execute trades OFF** and enable only the minimum read/market-data permissions needed for the read-only connection.
- Owner sets a weekly budget in the App. The App's currently documented budget control is between USD 1,000 and USD 20,000; do not assume this is GBP-denominated or silently convert it.
- Owner stores the API key and secret directly in the deployed server's secret manager. They must never be pasted into ChatGPT, issue comments, PRs, source files, browser storage, mobile bundles, or logs.
- When the owner later explicitly authorizes a live pilot, they may enable the App's Execute trades permission in the App. This must be a separate step from setting up the integration.
- The key expiry, permission state, and weekly budget should be checked and surfaced without exposing the key.
- Revocation/regeneration remains an owner-operated action in the Crypto.com App.

## 5. Runtime contract for the Professor

The upstream skill requires Node.js 18+, the `tsx` runner, shell execution, environment variables, JSON parsing, and multi-turn quote confirmation. Its documented scripts must be installed from the pinned upstream revision and verified by a SHA-256 manifest before use.

The existing repository read-only subprocess runner is **not compatible as-is**: it allowlists only the Exchange-derived read-only script set and pins an older source contract. Do not expand that allowlist in place. Create a separate App-specific runner with:
- a fixed absolute `tsx` executable and fixed script paths under a verified skill root;
- no shell, no caller-controlled executable, script path, or raw command;
- a reviewed immutable upstream commit and complete SHA-256 manifest covering every imported script/library file actually executed;
- minimal environment containing only required process variables and `CDC_API_KEY` / `CDC_API_SECRET`;
- bounded runtime and output, process termination on timeout, JSON envelope validation, and credential-string redaction;
- operation-level allowlists separating read, quote, and confirm capabilities;
- a hard disabled flag and explicit approval-token validation for confirm;
- tests using fake local scripts and fake secrets only.

Do not use `npx` in production because it can download packages at runtime. Provision and pin Node/tsx and dependencies during a controlled build. The upstream instruction to use `npx tsx` describes its reference workflow; the production runner must use an already-installed, verified `tsx` binary while preserving the official scripts as the sole API implementation.

## 6. Architecture

- **App Market/Account Adapter:** official App skill read commands, coin discovery, balance and trading-budget observations.
- **Quote Service:** validates a requested trade and obtains an App quotation; cannot confirm it.
- **Risk Engine:** checks approved assets, available funds, notional/exposure limits, weekly budget, stale inputs, and loss/circuit-breaker state.
- **Approval Service:** creates a short-lived, single-use approval bound to the exact quote.
- **Execution Gateway:** sole component permitted to call `trade.ts confirm`; disabled by default.
- **Trade Ledger:** durable quote, approval, execution result, and transaction-history reconciliation records; secrets excluded.
- **Professor Orchestrator:** can research, propose and request quotes, but cannot create approvals or bypass the gateway.

## 7. Delivery gates

### Gate A — Provider and source pin
- Confirm the account uses Crypto.com App Agent Key (owner has confirmed).
- Pin upstream source revision and record SHA-256 hashes for all App skill files.
- Review all scripts and imported helpers; explicitly exclude cash movement and key revocation commands.

### Gate B — Read-only connection
- Verify secret-manager wiring and the App Agent Key with trade permission OFF.
- Test balances, coin search, weekly limit and history against mocked responses first.
- If the owner later configures the key, perform read-only account verification only with their permission.

### Gate C — Quote-only
- Add strict purchase/sale/exchange schemas and quote parsing.
- Add quote expiry handling, source-wallet resolution, risk checks and UI presentation.
- Prove quote service cannot invoke confirm.

### Gate D — Approval-gated execution (disabled)
- Implement exact-quote approval, one-time tokens, duplicate prevention, uncertainty reconciliation and audit trail.
- Prove confirm is unreachable while disabled, without approval, after expiry, or with a changed quote.
- No live execution tests.

### Gate E — Owner-authorized live pilot
Requires separate explicit owner approval, reviewed deployment, trade permission enabled in the App, confirmed weekly budget, approved internal risk limits, and a human confirmation for every trade. The user must approve each individual quoted trade. No autonomous strategy execution is enabled by this document.

## 8. Known limitations and verification

- Crypto.com App and Crypto.com Exchange are separate product integrations. Do not infer that an Exchange feature exists in the App.
- The official App skill documents purchase, sale, and exchange through quotation/order scripts. It does not establish that the App supports Exchange-style limit orders, order books, order WebSockets, derivatives, leverage, or unattended algorithmic execution. Those capabilities are out of scope unless separately documented and reviewed.
- The official App Agent Key documentation describes a weekly trading budget and configurable execution permission. Actual available assets, currencies, regions, eligibility, fees, limits and order availability are account-dependent and must be verified through the App/API responses.
- Local fixture tests do not establish a live account connection.
- No credentials have been configured, no account has been connected, no trade has been quoted or placed, and no deployment has been performed.

## 9. Official references

- Crypto.com App Agent Key getting started: https://help.crypto.com/en/articles/13843782-getting-started
- Crypto.com App Agent Key management: https://help.crypto.com/en/articles/13843786-api-key-management
- Crypto.com App trading agent announcement: https://crypto.com/uk/product-news/openclaw-integration
- Official App trading skill: https://github.com/crypto-com/crypto-agent-trading/tree/main/crypto-com-app
- Pinned App skill source: https://github.com/crypto-com/crypto-agent-trading/tree/92e80c5527312d0acdf769f16511ba3c6db1f2fe/crypto-com-app

## 10. Approval boundary

This contract authorizes non-live engineering and testing only. It does not authorize credential creation, permission changes, account connection, live quotes against the user's account, order confirmation, money movement, deployment, merging, or autonomous trading.
