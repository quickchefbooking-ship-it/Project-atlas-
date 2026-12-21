# Professor trading paper-backtest capability

The trusted capability `trading.paper_backtest.run@1.0.0` lets the Professor
run a bounded historical spot simulation as a tenant plan step.

## Exact input contract

```json
{
  "instrument_name": "BTC_USD",
  "timeframe": "1h",
  "count": 100,
  "initial_cash": 1000
}
```

- `instrument_name` must be a syntactically valid Exchange pair; the provider
  independently confirms it is a tradable `CCY_PAIR` /
  `DIGITAL_CURRENCIES` instrument.
- Supported intervals are the adapter's fixed timeframe allow-list.
- Candle count is limited to 22–200 completed candles.
- `initial_cash` is hypothetical and denominated in the pair's quote currency.
  It is never read from a real wallet or account.
- A plan step must explicitly declare `trading:paper` and the caller must hold
  that scope. The capability will not infer these inputs from prose.

## Runtime behavior

1. Fetch public Crypto.com Exchange instrument metadata and completed OHLCV
   candles over HTTPS, without an API key.
2. Reject non-digital, non-spot, non-tradable, malformed or incomplete data.
3. Reject missing or irregular candle intervals.
4. Run the fixed EMA/ATR spot-only strategy with the configured risk, fee and
   slippage controls.
5. Return the data-source label, as-of timestamp, candle SHA-256, performance
   metrics and simulated trade details.

The result is persisted by the tenant plan execution repository as the
capability step output, keeping it inside the owning tenant's plan record.
The local PC CLI and SQLite ledger remain available for longer local research
runs and reproducibility.

## Security boundary

- Risk class: `local_computation`.
- Required scope: `trading:paper`.
- No side effects and no owner approval required for this simulation capability.
- No Crypto.com App Agent Key, Exchange private key, account balance or wallet
  access.
- No orders, deposits, transfers, withdrawals, leverage, margin or derivatives.
- Output always carries `execution_enabled=false`.
- The capability is not a live-trading adapter. No execution capability is
  registered.

This capability still requires a prepared tenant plan and the existing
execution controls. It does not dispatch itself or bypass the global execution
gate.
