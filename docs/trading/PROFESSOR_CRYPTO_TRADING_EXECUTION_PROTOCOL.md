# Professor Crypto Trading — Execution Protocol

**Status:** Architecture proposal / implementation specification  
**Date:** 21 December 2026  
**Parent work:** Crypto.com read-only foundation in PR #145  
**Branch:** `professor/crypto-trading-execution-protocol-2026-12-21`

## 1. Objective

Build the Professor Trading arm to support the complete cryptocurrency workflow: market research, strategy evaluation, paper trading, controlled order execution, order monitoring, reconciliation and performance review.

Read-only account access is a foundation only. It is not the completed trading capability. Execution is a separate service boundary and must not be added by weakening the existing read-only adapter.

## 2. Scope and venue boundaries

### Initial execution scope
- Crypto.com Exchange **spot** trading only.
- BUY and SELL order lifecycle: submit, inspect, monitor, cancel and reconcile.
- Supported order types are determined from the exact Exchange API contract and validated instrument metadata.
- Public market data and authenticated account data remain separate capabilities.
- Trading 212 Invest/ISA and ActivTrades/MT5 CFD remain separate provider adapters. No shared credentials, symbols, order semantics or execution code.

### Explicitly out of scope for first live release
- Withdrawals, deposits, internal transfers and API-key administration.
- Margin, leverage, perpetuals, futures and options.
- Cross-exchange arbitrage or routing.
- Unattended strategy-generated live orders.
- Any action that moves money other than the specifically approved spot order workflow.

Derivatives may be assessed later as a separate project with independent risk controls and approval.

## 3. Service architecture

1. **Market Data Service** — public ticker, order book, trades and candle data; timestamps, source and stale-data detection.
2. **Portfolio Service** — read-only balances, available funds, asset valuation and exposure.
3. **Strategy Engine** — versioned strategies, signals, entry/exit conditions and explainable rationale. It cannot call exchange write endpoints.
4. **Risk Engine** — pre-trade validation, position sizing, concentration limits, order notional limits, daily loss limits, exposure limits, market-data freshness and trading-session state.
5. **Paper Broker** — simulated order lifecycle using market data, fees and conservative slippage assumptions. It cannot access exchange trade credentials.
6. **Execution Gateway** — sole component allowed to hold/use trade-enabled credentials. It accepts signed internal order intents only after risk approval and applicable human approval.
7. **Order State Service** — durable order intents, client order IDs, exchange order IDs, asynchronous status updates, fills and reconciliation.
8. **Audit and Monitoring** — append-only decision and execution events, metrics, alerts and redacted logs.
9. **Professor Orchestrator** — coordinates research, strategy and review. It cannot bypass Risk Engine or Execution Gateway.

## 4. Order lifecycle

The Crypto.com Exchange API documentation describes private create/amend/cancel operations as asynchronous. A successful request acknowledgement is not proof that an order has been accepted or filled. The system must subscribe to authenticated order/trade updates and reconcile with exchange order and trade queries.

Required lifecycle:
1. Strategy emits a proposed order intent with strategy/version, signal evidence and expiry.
2. Risk Engine validates instrument, side, quantity, price/notional, available balance, exposure, daily loss, duplicate intent, market-data freshness and current mode.
3. Human approval is obtained when required by the configured operating policy.
4. Execution Gateway creates a unique client order ID and persists the intent before submission.
5. Gateway submits exactly one validated request and records the exchange acknowledgement.
6. Order State Service consumes user order/trade updates and records partial fills, fills, rejections, cancellations and expiry.
7. Reconciliation compares local state with exchange open orders, order detail, history and fills.
8. Portfolio and strategy performance are updated only from confirmed exchange events, never from request acknowledgement alone.

A timeout after submission is an uncertain outcome. Do not blindly retry. Reconcile by client order ID/order history first to prevent duplicate orders.

## 5. Permission and credential model

- Separate API credentials by environment and purpose.
- Read-only credentials for research/portfolio access.
- Trade-enabled credential only for the isolated Execution Gateway.
- Withdrawal, transfer and key-management permissions must remain disabled.
- Use a managed secret store; never commit keys or place them in logs, browser code, mobile code, prompts or PR text.
- Prefer exchange IP allowlisting where supported and operationally practical.
- Rotate/revoke credentials through the exchange's security process, not through the Professor trading adapter.
- No credential is to be created, activated or tested as part of this documentation change.

## 6. Modes and activation gates

| Mode | Behaviour | Exchange write calls |
|---|---|---|
| Research | Market/account analysis | None |
| Paper | Simulated orders and fills | None |
| Shadow | Live signals compared with simulated outcomes | None |
| Live-approved | Execution Gateway may submit orders within approved limits | Only after explicit owner activation |

Default state is **Research**. Live order allowance is zero until a separate configuration and approval process has been completed. A deployment or passing CI test must never turn on live trading.

## 7. Mandatory risk controls

- Per-order notional cap and per-asset position cap.
- Total portfolio exposure cap and concentration limits.
- Daily realised + unrealised loss stop.
- Maximum number of open orders and maximum order frequency.
- Instrument allowlist and quote-currency allowlist.
- Price collar / slippage tolerance and minimum liquidity checks.
- Reject stale or inconsistent market data.
- Validate exchange tick size, quantity step, minimum quantity and minimum notional.
- Prevent duplicate submissions with durable idempotency keys.
- Reject strategy versions not explicitly enabled.
- Circuit breaker on repeated API errors, rejected orders, WebSocket loss or reconciliation mismatch.
- Manual global pause; no new orders while paused.
- Emergency procedure to stop submissions and reconcile/cancel outstanding orders under a separately tested policy.
- Risk limits are configuration values requiring owner approval; do not invent or silently loosen them.

## 8. Security and testing requirements

- Unit tests for risk rules, order validation, idempotency and state transitions.
- Contract tests against pinned official API schemas using mocked responses.
- Integration tests in a sandbox/test environment if the venue supports the required spot functionality.
- Fault injection for network timeout, duplicate events, delayed events, partial fills, rejected orders, rate limits, disconnects and process restarts.
- Verify that every write route is inaccessible from browser/mobile clients and strategy modules.
- Tenant/account isolation, least privilege, secret redaction and append-only audit trail.
- No live order is used as a test.
- CI must prove that live execution is disabled by default and that the execution gateway refuses missing risk approval.

## 9. Delivery sequence and exit criteria

### Phase A — Runtime and integration foundation
Identify the actual deployed Professor backend and environment; confirm repository entry point, runtime, secret manager, database and deployment process. No deployment in this phase.

### Phase B — Market data and portfolio
Implement normalized market data, instrument metadata, account observations, provenance, freshness and rate-limit handling. Exit only when contract tests and failure tests pass.

### Phase C — Strategy and paper broker
Implement versioned strategy interfaces, backtesting with realistic fees/slippage, paper order lifecycle and performance reports. Exit only after repeatable tests and documented strategy metrics.

### Phase D — Execution gateway in disabled mode
Implement order-intent schema, risk engine, approvals, idempotency, exchange order adapter, WebSocket event consumer and reconciliation. All external write calls remain blocked by configuration.

### Phase E — Staging verification
Use mocks and any officially supported sandbox/test environment. Demonstrate create/cancel/order-state/reconciliation flows without real funds. Prove emergency stop and recovery behaviour.

### Phase F — Owner-approved live pilot
Requires a separate explicit approval, confirmed API permission scope, approved risk limits, approved instrument list, verified account and reviewed deployment. Start with owner-defined small limits and human confirmation for each order. No unattended autonomous trading until separately assessed and approved.

## 10. Current state and next engineering task

- PR #145 remains draft/open/unmerged and contains the read-only foundation only.
- The read-only adapter remains disabled by default and blocks execution.
- This branch records the full execution architecture without adding any live trading code.
- Next implementation task: inspect and verify the actual Professor backend entry point and deployment runtime; then implement the market-data/instrument metadata contract and paper broker before introducing exchange write operations.

## 11. Official API references

- Crypto.com Exchange API v1 overview: https://exchange-docs.crypto.com/spot/index.html
- Trading and order lifecycle: https://exchange-developer.crypto.com/exchange/v1/docs/api/websocket/trading
- Full REST API reference: https://exchange-developer.crypto.com/exchange/v1/docs/api/rest-single-page/

The official documentation states that order create/amend/cancel operations are asynchronous and that order/trade WebSocket events are used to follow their lifecycle. Treat the exact instrument, order-type and account requirements as authoritative at implementation time; do not assume that an endpoint for derivatives or another regional product applies to spot trading.

## 12. Approval boundary

This specification authorizes architecture and non-live implementation only. It does not authorize account connection, credential activation, order placement, money movement, deployment, merging or autonomous live trading.
