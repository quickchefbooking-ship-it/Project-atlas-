# Crypto.com Read-only Adapter Contract

## Status
Prototype boundary added in `atlas_engine/crypto_com_readonly.py`. Disabled by default. No runtime runner, credential wiring, API connection or integration round-trip is implemented.

## Security model
The Professor-facing adapter exposes only a fixed enum of read-only operations:
- fiat, crypto or all balances;
- one crypto-token balance;
- coin search.

It does not expose trading, withdrawals, transfers or API-key administration. Calls are denied when the adapter is disabled. Invalid runner responses fail closed.

## Runtime runner requirement
A separate reviewed runtime implementation of `ReadOnlySkillRunner` is required. It must:
1. Invoke only the pinned Crypto.com upstream TypeScript scripts for the allowlisted read-only commands.
2. Use a fixed argument vector, never shell interpolation or `shell=True`.
3. Reject every operation not represented by `CryptoComOperation`.
4. Keep credentials in the runtime secret store and redact them from all output.
5. Bound execution time and stdout/stderr size.
6. Parse JSON strictly and return only `{"ok": true, "data": {...}}` on success.
7. Never invoke trade, fiat withdrawal, deposit-email, transfer or key-revocation scripts.
8. Be covered by tests that assert blocked operations never start a subprocess.

The upstream skill's scripts and dependencies still require full source review and version pinning before runtime installation. This Python boundary does not bypass the upstream skill's instruction to use its TypeScript scripts for API interactions.

## Owner approval
This adapter is observation-only. It cannot approve or execute financial actions. Any future order capability must be a separately designed system, disabled by default, with exact-action authenticated owner approval, expiry, replay prevention and audit evidence. No live trading is approved.
