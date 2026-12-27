# Professor Crypto.com spot paper runner

This local workflow composes the public market-data adapter, the deterministic
spot-only backtester and the append-only SQLite paper ledger.

## Run sequence

1. Request public Crypto.com Exchange instrument metadata.
2. Confirm the selected instrument is a tradable
   `CCY_PAIR` / `DIGITAL_CURRENCIES` instrument.
3. Fetch a bounded set of completed OHLCV candles.
4. Reject insufficient history, malformed candles or missing/irregular
   intervals.
5. Run the spot-only backtest using next-open fills, adverse fees/slippage and
   conservative stop/target handling.
6. Persist strategy version/config, market-data provenance, candle digest,
   performance metrics and individual simulated trades atomically.

## Configuration

The caller must explicitly supply a local SQLite database path, run ID,
instrument, timeframe, candle count, hypothetical starting cash, market-data
as-of timestamp and record creation timestamp. The runner does not infer or
read the user's real account balance.

## Safety boundary

- Public unauthenticated Exchange market-data GET calls only.
- No Crypto.com App Agent Key, Exchange private API key or secret.
- No App account connection, balance lookup, orders, deposits, transfers or
  withdrawals.
- No leverage, margin or derivatives.
- All results have `execution_enabled=false`.
- The SQLite database stores research results, not live positions or account
  balances.

This is a local development function and is not yet exposed as a production
Professor capability or web endpoint. The next step is a reviewed capability
registration with strict input schemas, local-write boundaries and monitoring.
