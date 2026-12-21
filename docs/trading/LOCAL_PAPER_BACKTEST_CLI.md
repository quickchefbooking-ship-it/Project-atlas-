# Running a local Professor paper backtest

Once the repository is checked out on the PC, create a folder for the local
research database, then run from the repository root:

```powershell
mkdir data
py -3.11 -m atlas_trading.cli --db-path .\data\crypto-paper.sqlite --instrument BTC_USD --timeframe 1h --count 250 --initial-cash 1000
```

The starting cash is hypothetical and is expressed in the instrument's quote
currency. For `BTC_USD`, that means USD; for `BTC_USDT`, it means USDT. It is
not read from or connected to any real wallet.

The command fetches completed public Crypto.com Exchange spot candles, runs the
research strategy, and writes an immutable paper-run record to the SQLite file.
It prints a JSON summary containing the run ID, data hash, return, drawdown,
trade count, fees and net PnL.

## Safety

- No App Agent Key or Exchange API key is needed.
- No Crypto.com App account is accessed.
- No private API, orders, deposits, transfers or withdrawals are available.
- No leverage, margin or derivatives.
- The CLI has no live-trading option; every result reports
  `execution_enabled=false`.

For an initial test, use a small candle count and review the source, instrument,
and quote currency before increasing the historical window. The current
adapter caps a single request at 500 candles and rejects gaps when the runner
validates the interval.
