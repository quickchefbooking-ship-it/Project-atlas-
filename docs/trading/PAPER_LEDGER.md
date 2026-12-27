# Professor paper-backtest ledger

The paper ledger stores historical simulation outputs in SQLite. It is local
research persistence only; it is not an account ledger and is never used to
submit, authorize or reconcile exchange orders.

## What is stored

Each run records:
- Stable caller-supplied run ID and strategy name/version.
- Market-data source, instrument and timeframe.
- First/last candle timestamps and candle count.
- SHA-256 digest of the canonical ordered OHLCV candle series.
- Canonical strategy configuration and summary metrics.
- Creation timestamp.

Each trade is stored as a child row with entry/exit timestamps, simulated
quantity/prices, gross PnL, fees, net PnL and exit reason.

## Integrity controls

- Run and trade records are append-only; SQLite triggers reject UPDATE/DELETE.
- A run ID is unique. Re-recording the same ID is rejected.
- Run summary gross PnL, fees and net PnL must reconcile to individual trades.
- Only results with `execution_enabled=false` can be recorded.
- Run metadata and trades are inserted in one `BEGIN IMMEDIATE` transaction.
- A candle-series SHA-256 digest allows later verification that a backtest used
  the same ordered source data.

## Boundaries and remaining work

This prototype does not yet provide tenant partitioning, a web API, encryption
at rest, retention controls, or a scheduled runner. It must not be exposed as a
multi-user production service without those controls and an owner-approved
data-governance design.

The next integration step is to register the paper runner as a local,
non-external Professor capability, then persist run provenance and outcomes
without allowing the learning system to modify strategy code automatically.
