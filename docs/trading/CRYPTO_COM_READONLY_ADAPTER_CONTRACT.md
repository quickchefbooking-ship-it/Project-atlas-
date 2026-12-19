# Crypto.com Read-only Adapter Contract

## Status

Prototype boundary exists in `atlas_engine/crypto_com_readonly.py`. It is disabled by default. No runtime runner, credential wiring, API connection or integration round-trip is implemented. This document specifies the reviewed command boundary; it does not claim that the commands have been installed or run.

## Approved upstream command map

The upstream `crypto-com-app` skill documents these commands. The Professor may invoke only the following fixed command forms:

| Professor operation | Upstream script invocation | API behaviour observed in source |
| --- | --- | --- |
| `balances_fiat` | `scripts/account.ts balances fiat` | GET fiat account |
| `balances_crypto` | `scripts/account.ts balances crypto` | GET crypto account and portfolio |
| `balances_all` | `scripts/account.ts balances all` | GET fiat account, crypto account and portfolio |
| `token_balance` | `scripts/account.ts balance <validated-symbol>` | GET crypto account and currency allocation |
| `coin_search` | `scripts/coins.ts search <JSON-argument>` | GET coin discovery endpoint |

For coin search, the runner must construct JSON itself using a JSON serializer, with the user keyword limited to 1–100 characters and fixed values for `sort_by=rank`, `sort_direction=asc`, `native_currency=USD`, and `page_size=10`. It must never concatenate user input into a shell command or accept caller-supplied JSON.

The upstream account script also contains `trading-limit`, `resolve-source`, and `revoke-key`. They are not in this adapter's allowlist. In particular, `revoke-key` issues a POST and is expressly prohibited. No trade, quotation, cash-management, bank-account, deposit-email, withdrawal, transfer, history, or key-administration command is permitted through this read-only boundary.

## Security model

The Professor-facing adapter exposes only a fixed enum of read-only operations:
- fiat, crypto or all balances;
- one crypto-token balance;
- coin search.

It does not expose trading, withdrawals, transfers or API-key administration. Calls are denied when the adapter is disabled. Invalid runner responses fail closed.

The reviewed upstream source uses `apiGet` for the five approved commands above. Its shared API helper also defines `apiPost`; therefore a generic command router or generic API-method interface is not acceptable. The runtime runner must use a closed mapping from enum values to fixed script paths and argument arrays.

## Runtime runner requirements

A separate reviewed runtime implementation of `ReadOnlySkillRunner` is required. It must:

1. Use a reviewed, immutable upstream revision and verify the installed skill files against that revision before enabling the adapter.
2. Invoke only the five fixed command forms in the approved command map.
3. Use a fixed argument vector with `shell=False`; do not expose arbitrary script paths, commands, arguments, HTTP methods or URLs.
4. For coin search, serialize a fixed JSON object internally; never accept raw JSON from the caller.
5. Supply only the two required credential environment variables from the runtime secret store, plus a minimal known-good process environment. Never place credentials in source, Git history, request bodies, logs or error messages.
6. Bound execution time and stdout/stderr size; parse exactly one JSON result and require `ok: true` plus an object-valued `data` field.
7. Redact secrets and reject unexpected output. Do not return raw stderr to the user.
8. Never invoke `trade.ts`, `fiat.ts`, `revoke-key`, `trading-limit`, `resolve-source`, or any unrecognised command.
9. Include tests proving invalid operations and malformed input never start a subprocess, and proving no secret appears in logs, exceptions or returned observations.
10. Remain disabled unless an operator explicitly enables the read-only integration after deployment configuration and test evidence are reviewed.

The upstream skill requires its TypeScript scripts for API interactions. Do not replace them with direct HTTP requests, `curl`, or a separate signing implementation.

## Owner approval

This adapter is observation-only. It cannot approve or execute financial actions. Any future order capability must be a separately designed system, disabled by default, with exact-action authenticated owner approval, expiry, replay prevention and audit evidence. No live trading is approved.
