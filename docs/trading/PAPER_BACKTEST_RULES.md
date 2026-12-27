# Professor spot paper-backtest rules

This is a deterministic historical simulation. It does not connect to an exchange,
submit orders, or imply that the strategy is profitable.

## Execution assumptions

- Long-only spot positions; no leverage, shorting, margin or derivatives.
- Signals are calculated using completed candles available before the next
  simulated candle opens.
- Entries and strategy exits fill at the next candle open, not at the signal
  candle close.
- Configured slippage is applied adversely to both entry and exit.
- Configured taker fees are charged on both sides.
- Position quantity is limited by the configured risk budget and allocation
  cap, and cannot exceed available simulated cash.
- Stops and targets are derived from ATR and the configured risk multiples.
- If stop and target are both touched within one OHLC candle, stop is assumed
  to have happened first. This is deliberately conservative because OHLC data
  does not reveal intrabar order.
- If price gaps through a stop or target, the simulated exit uses the candle
  open and applies adverse exit slippage.
- Any open position is force-closed at the final close for end-of-test equity.
- Optional expected candle interval validation rejects missing or irregular
  timestamps rather than silently treating gaps as continuous data.

## Metrics

The result reports final equity, return, maximum marked-to-market drawdown,
trade count, win rate, gross PnL, fees, net PnL, individual trades and the
equity curve. The equity curve is before hypothetical liquidation fees on
unrealized positions; realized trades include both entry and exit fees.

## Research limitations

This first version is a baseline simulator, not a production-grade execution
model. Before any decision about live trading, the team must add and validate:
- Multi-page historical candle retrieval and data-gap/provenance records.
- Independent price-source comparisons and symbol/quote-currency confirmation.
- Realistic spread, partial fills, market impact, minimum order size and
  exchange fee tiers.
- Walk-forward / out-of-sample evaluation, parameter sensitivity and regime
  analysis.
- Persistent paper ledger and forward paper-trading over a meaningful period.
- Operational monitoring, kill switches, failure recovery and separate
  action-specific owner approval.

No performance result should be treated as an expected future return.
