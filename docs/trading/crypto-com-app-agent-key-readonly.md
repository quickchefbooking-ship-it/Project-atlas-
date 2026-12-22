# Crypto.com App Agent Key — read-only connector

This connector is for the **Crypto.com App Agent Key API** at `https://wapi.crypto.com`. It is not the Crypto.com Exchange public market-data adapter used by the paper-trading workflow.

## Credentials

Set `CDC_API_KEY` and `CDC_API_SECRET` as server-side Replit Secrets (or equivalent environment secrets). Never paste them into chat, commit them, expose them in browser code, or include them in logs. The client reads only these environment variables.

## Current allowlist

The client exposes signed GET requests only. The official Crypto.com App skill confirms the API success envelope is `ok: true` (not `code: 0`), and the weekly trading-limit read uses `/v1/api-keys/current`; callers must extract only the weekly limit values and must never return the complete API-key object to the browser:

- `/v1/fiat-account`
- `/v1/crypto-account`
- `/v1/portfolio`
- `/v1/api-keys/current`
- `/v1/transactions`\n- `/v1/api-keys/current` (weekly limit only; strictly filter the response)

The official Crypto.com `crypto-agent-trading/crypto-com-app` source confirms the fixed host `https://wapi.crypto.com`, the `CDC_API_KEY` / `CDC_API_SECRET` environment variables, Base64 HMAC-SHA256 over timestamp + uppercase HTTP method + path + body, with an empty body for these GET requests. The client sends the documented `Cdc-Api-Key`, `Cdc-Api-Timestamp` and `Cdc-Api-Signature` headers.

## Hard boundaries

- No order, quote, trade, transfer, deposit, withdrawal or bank endpoint is present.
- The path allowlist rejects every endpoint not explicitly listed.
- The client does not expose a generic request method to callers.
- It does not log credentials or signatures.
- The Agent Key must separately be configured with view-market-data and view-balance permissions only; trade and withdrawal permissions remain OFF.
- This module is not yet wired into the Professor capability registry, account dashboard or deployed runtime. A real account test requires the user to add the two secrets directly in the hosting provider's secret manager.
- No real account call is made by unit tests; tests use a mocked HTTP response.

## Next integration steps

1. Run the focused tests and full CI.
2. Add server-side health/status reporting that reveals connection state but never credential values.
3. Register a tenant-scoped read-only capability for account/portfolio snapshots.
4. Configure secrets directly in Replit and run a controlled read-only account test.
5. Keep trading disabled until a separate, explicitly approved implementation and risk review.
\n\n## Official contract references\n\n- https://github.com/crypto-com/crypto-agent-trading/tree/main/crypto-com-app\n- https://github.com/crypto-com/crypto-agent-trading/blob/main/crypto-com-app/scripts/lib/api.ts\n- https://github.com/crypto-com/crypto-agent-trading/blob/main/crypto-com-app/scripts/account.ts\n- https://help.crypto.com/en/articles/13843786-api-key-management\n\nThe official account script reads weekly limit values `weekly_trading_limit_in_usd` and `remaining_weekly_trading_limit_in_usd` from the `api_key` object. Only derived `used`, `limit`, `remaining` and currency fields may be exposed; never serialize the full object. The official scripts also include write-capable trading and cash-management operations. Those are expressly excluded from this read-only integration.\n