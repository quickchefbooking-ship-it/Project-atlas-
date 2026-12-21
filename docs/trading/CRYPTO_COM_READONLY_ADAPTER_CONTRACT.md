# Crypto.com Read-only Adapter Contract

## Status

The Professor-facing boundary exists in `atlas_engine/crypto_com_readonly.py`. A concrete fixed-command subprocess runner now exists in `atlas_engine/crypto_com_subprocess_runner.py`. Both remain disabled by default at the adapter level. No production secret-store implementation, deployment wiring, Crypto.com installation or API round-trip is configured.

## Approved upstream command map

The reviewed upstream `crypto-com-app` skill revision is `92e80c5527312d0acdf769f16511ba3c6db1f2fe`. Only these exact command forms are supported:

| Professor operation | Fixed upstream script invocation | Source behaviour |
| --- | --- | --- |
| `balances_fiat` | `scripts/account.ts balances fiat` | GET fiat account |
| `balances_crypto` | `scripts/account.ts balances crypto` | GET crypto account and portfolio |
| `balances_all` | `scripts/account.ts balances all` | GET fiat account, crypto account and portfolio |
| `token_balance` | `scripts/account.ts balance <validated-symbol>` | GET crypto account and currency allocation |
| `coin_search` | `scripts/coins.ts search <JSON-argument>` | GET coin discovery endpoint |

Coin-search JSON is built internally with a JSON serializer: keyword 1–100 characters, `sort_by=rank`, `sort_direction=asc`, `native_currency=USD`, and `page_size=10`. The caller cannot supply raw JSON, script paths, executable names or extra arguments.

The upstream skill is not read-only overall. Trading, quote/confirmation, cash management, bank-account, deposit-email, withdrawal, transfer, history, key-administration, `trading-limit`, `resolve-source` and `revoke-key` operations are prohibited. The shared upstream API helper supports POST, so no generic command or HTTP-method interface is permitted.

## Runner controls implemented

- Exact five-member `CryptoComOperation` enum; unknown operation values rejected before secrets are read or a process is started.
- Fixed script paths under the configured skill root and fixed argument arrays; `subprocess.Popen(..., shell=False)`.
- No `npx` invocation or package download at runtime; the operator must provide an already-installed absolute TypeScript runner executable.
- Requires the exact reviewed upstream commit identifier and SHA-256 hashes for both `scripts/account.ts` and `scripts/coins.ts`; source mismatch fails configuration.
- Reads only `CDC_API_KEY` and `CDC_API_SECRET` through an injected `SecretStore` protocol; no production secret-store implementation is included.
- Passes a minimal environment and credentials only to the child process environment.
- Uses temporary files, bounded runtime and output sizes, rejects nonzero exit, invalid UTF-8/JSON, non-object payloads or responses without `ok: true` and object-valued `data`.
- Does not expose raw stderr, child output on failure, or underlying process exceptions.
- Coin-search keyword and token symbol validation happens before credentials are read or a subprocess starts.
- Adapter remains disabled by default; this code is not connected to any live credentials.

## Runtime configuration still required

1. Install the upstream skill at the reviewed immutable revision in the actual backend/agent runtime.
2. Generate and independently verify the SHA-256 manifest for the two exact script files from that installed revision. Do not guess or copy hashes from a different checkout.
3. Provide the absolute path to a preinstalled, reviewed TypeScript runner executable (not `npx`).
4. Implement the `SecretStore.get_secret(name)` interface using the deployment's actual secret manager. Never implement it using source files, GitHub variables exposed to build logs, chat messages or local plaintext configuration.
5. Add runtime-level integration wiring and deployment-specific tests. Keep the feature disabled until owner review and explicit enablement.
6. Complete a read-only round-trip and confirm provenance, timestamps, stale-data handling, rate limits and redacted logs.

## Verification requirements

Subprocess tests must prove the fixed command mapping, shell metacharacters remain argument data, invalid operations do not spawn, source hash mismatch fails closed, secrets are not exposed through error messages, invalid JSON is rejected, and timeouts terminate the child. These tests are mocked/local process tests; they do not prove Crypto.com connectivity or endpoint behaviour.

## Owner authority

This is an observation-only integration. No trade, order, deposit, withdrawal, transfer or key-revocation capability is available. Any future execution capability requires a separately designed, disabled-by-default system and exact-action authenticated owner approval. No live trading is approved.
