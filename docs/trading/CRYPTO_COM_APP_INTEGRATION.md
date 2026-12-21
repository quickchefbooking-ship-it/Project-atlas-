# Crypto.com App integration — staged design

**Status: research and interface planning only. No credentials stored; no account
connection, order placement, or live trading is implemented by this document.**

## Confirmed product boundary

Crypto.com documents an Agent Key for the Crypto.com App. Its permissions
include market-data access and an execute-trades permission; portfolio balance
access is described as always enabled. The App exposes a weekly trading budget,
key expiry, and a manual-confirmation option where supported. The secret is
shown only once and must never be pasted into chat, committed to Git, or stored
in plaintext configuration.

Official references (checked 21 December 2026):
- https://help.crypto.com/en/articles/13843782-getting-started
- https://help.crypto.com/en/articles/13843786-api-key-management
- https://crypto.com/en/ai-trading
- https://crypto.com/uk/product-news/openclaw-integration

Crypto.com also describes a public MCP market-data server that does not require
an API key and does not provide account or balance access. That is a distinct
interface from the App Agent Key.

## Staged connection plan

1. Public market data first: choose and document a supported public market data
   source; normalize closed OHLCV candles into the Candle model.
2. Read-only App identity second: only after the exact Agent Key request,
   response, signing, expiry, and permission contracts are verified against
   Crypto.com's current official skill/API specification. Keep execute-trades
   disabled.
3. Research engine: calculate signals from completed candles, estimate
   round-trip fees and slippage, apply position-risk caps, and record results.
4. Paper-trading ledger: simulate fills with conservative costs and persist
   every signal, rejection, hypothetical fill, and outcome. Never send orders.
5. Separate execution review: only after documented backtest and forward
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

## Open integration questions

Before implementing a live adapter, confirm from Crypto.com's official,
current App Agent Key specification:
- Base URL, authentication/signature algorithm, canonical request format.
- Exact market-data and portfolio endpoints and response schemas.
- Whether the Agent Key supports historical OHLCV candles or only insights.
- Rate limits, error/retry semantics, key revocation/expiry behavior.
- Whether per-trade confirmation is available for the intended App/API flow.

Do not substitute Crypto.com Exchange API endpoints for the App Agent Key:
they are separate products and may have different credentials, permissions,
account types, and signing requirements.
