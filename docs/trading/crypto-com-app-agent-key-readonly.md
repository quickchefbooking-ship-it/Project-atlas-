# Crypto.com App Agent Key — read-only connector

This connector is for the Crypto.com App Agent Key API, separate from Crypto.com Exchange public market data.

## Official contract

The implementation follows the official Crypto.com Agent Key materials:

- https://github.com/crypto-com/crypto-agent-trading/tree/main/crypto-com-app
- https://github.com/crypto-com/crypto-agent-trading/blob/main/crypto-com-app/scripts/lib/api.ts
- https://github.com/crypto-com/crypto-agent-trading/blob/main/crypto-com-app/scripts/account.ts
- https://help.crypto.com/en/articles/13843786-api-key-management

Confirmed integration details include the fixed host `https://wapi.crypto.com`, server environment variables `CDC_API_KEY` and `CDC_API_SECRET`, Base64 HMAC-SHA256 signing, and the `ok: true` success envelope.

## Credentials

Set `CDC_API_KEY` and `CDC_API_SECRET` only as server-side Replit Secrets. Never paste them into chat, commit them, expose them in browser code, or include them in logs.

## Read-only allowlist

The client exposes only signed GET operations:

- `/v1/fiat-account`
- `/v1/crypto-account`
- `/v1/portfolio`
- `/v1/transactions`
- `/v1/api-keys/current` — used only to derive weekly limit information.

The official account script reads `weekly_trading_limit_in_usd` and `remaining_weekly_trading_limit_in_usd` from the `api_key` object. A future API route must return only derived limit/remaining/used values and must never serialize the full API-key object.

## Security boundaries

- The host is fixed in code to `https://wapi.crypto.com`; callers cannot override it.
- Redirects are rejected so credential headers cannot be forwarded to another host.
- Only allowlisted GET paths are accepted.
- No trade, order, quote, transfer, deposit, withdrawal or bank operation is exposed.
- Errors are generic and do not include credentials, signatures or provider response bodies.
- The Agent Key itself must have view permissions only; trade and withdrawal permissions stay OFF.
- This module is not yet integrated into the current Replit FastAPI backend or deployed runtime.
- Unit tests use mocked transport; no real account request has been made.

## Remaining integration steps

1. Port the client into the current Replit `app/` package, not the legacy `atlas_trading` package.
2. Add a strict default-off feature flag and server-side secret settings.
3. Add owner-protected read routes with typed, filtered response models.
4. Add tests for disabled/missing configuration, timeout, rate limiting, redaction, owner access and forbidden write paths.
5. Add a distinct status surface only after backend tests pass.
6. Configure credentials directly in Replit Secrets and perform a controlled read-only account verification.
7. Keep live trading disabled unless separately designed, reviewed and explicitly approved.
