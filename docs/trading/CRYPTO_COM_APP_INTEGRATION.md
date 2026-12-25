# Crypto.com App integration — staged design

**Status: integration contract researched; no credentials stored; no account
connection, order placement, or live trading is implemented by this document.**

## Confirmed App API contract

Crypto.com's official crypto-agent-trading repository separates two products:
- Crypto.com App skill: API base URL https://wapi.crypto.com.
- Crypto.com Exchange skill: separate Exchange API and separate account/key model.

For the App skill, the official TypeScript client documents:
- Environment variables CDC_API_KEY and CDC_API_SECRET.
- HMAC-SHA256 request signing.
- Headers Cdc-Api-Key, Cdc-Api-Timestamp, and Cdc-Api-Signature.
- A signed request payload built from timestamp, HTTP method, path, and JSON body.
- The official skill requires all API interactions to use its TypeScript scripts,
  not ad-hoc curl/fetch calls.
- Node.js 18+ and npx tsx are prerequisites.
- Coin discovery/price information is available through the coins command.
- Trade operations use quotation then a separate confirmation step.

Official implementation references:
- https://github.com/crypto-com/crypto-agent-trading
- https://github.com/crypto-com/crypto-agent-trading/tree/main/crypto-com-app
- https://help.crypto.com/en/articles/13843782-getting-started
- https://help.crypto.com/en/articles/13843786-api-key-management
- https://crypto.com/en/ai-trading

The App Agent Key settings expose market-data permission and an execute-trades
permission; portfolio balance access is described as always enabled. Key expiry
and weekly trading limits are configurable. The secret is shown only once.
Never paste it into ChatGPT, commit it to Git, or store it in source files.

Crypto.com also describes a public MCP market-data server that requires no API
key and does not provide account or balance access. It is a separate interface
from the App Agent Key.

## What this means for Atlas

The official App skill's coin discovery response includes prices and percentage
changes, but that is not the same as a historical OHLCV candle feed. The EMA
and ATR research engine in this repository therefore still needs a verified
historical candle source before meaningful backtesting can begin.

The first App adapter should be a tightly allow-listed wrapper around the
official App skill's read-only commands only. It must not expose trade quote or
confirm commands to the Professor at this stage. No cash-management, deposit,
withdrawal, transfer, or order capability will be registered.

## Staged connection plan

1. **Public market data:** select a verified public candle source; normalize
   completed OHLCV candles into the Candle model. No private credentials.
2. **Read-only App connection:** use the official Crypto.com App skill's
   documented scripts and environment configuration. Keep execute-trades
   disabled in the App Agent Key settings.
3. **Research engine:** calculate signals from completed candles, estimate
   round-trip fees and slippage, apply position-risk caps, and record results.
4. **Paper-trading ledger:** simulate fills with conservative costs and persist
   every signal, rejection, hypothetical fill, and outcome. Never send orders.
5. **Separate execution review:** only after documented backtest and forward
   paper-trading evidence, threat review, owner approval binding, and an
   explicit user decision. Execution must be a separate capability, not part
   of the strategy module.

## Current controls

- Spot-long research only; no leverage, derivatives, shorting, or withdrawals.
- Default maximum risk budget is 0.5% of hypothetical account equity per idea.
- Default allocation cap is 10% of hypothetical equity.
- Fee and slippage assumptions are configurable and included in edge checks.
- The strategy consumes completed candles and has no network or credential code.
- A BUY result is a research proposal, not an order or a recommendation.
- No profitability claim is made; costs, overfitting, market regimes, and
  execution quality can invalidate apparent historical performance.

## Remaining integration checks

Before writing the App adapter, verify:
- Current official skill version and exact supported read-only commands.
- The actual App Agent Key permissions available to this account/region.
- Whether a suitable OHLCV feed can be sourced from Crypto.com public endpoints
  without mixing App credentials with Exchange account credentials.
- Rate-limit, retry, and key-revocation behavior for each read-only operation.

Do not substitute Crypto.com Exchange private API endpoints for the App Agent
Key. They are separate products with different credentials and permissions.
