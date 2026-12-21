"""Command-line entry point for a local, research-only Crypto.com spot backtest."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
import uuid

from .crypto_com_exchange_market_data import TIMEFRAME_MS, MarketDataError
from .paper_runner import run_crypto_spot_paper_backtest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m atlas_trading.cli",
        description="Run a local Crypto.com Exchange public-data spot paper backtest. This never places trades.",
    )
    parser.add_argument("--db-path", required=True, help="Local SQLite file path for the paper-results ledger.")
    parser.add_argument("--instrument", default="BTC_USD", help="Crypto.com Exchange spot pair, e.g. BTC_USD or BTC_USDT.")
    parser.add_argument("--timeframe", choices=tuple(TIMEFRAME_MS), default="1h")
    parser.add_argument("--count", type=int, default=250, help="Number of completed candles (2-500).")
    parser.add_argument("--initial-cash", type=float, required=True, help="Hypothetical starting cash in the instrument's quote currency.")
    parser.add_argument("--run-id", default=None, help="Optional unique run identifier; one is generated if omitted.")
    parser.add_argument("--end-ts-ms", type=int, default=None, help="Optional as-of time in Unix milliseconds; defaults to now.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    now_seconds = int(time.time())
    run_id = args.run_id or ("paper-" + uuid.uuid4().hex)
    end_ts_ms = now_seconds * 1000 if args.end_ts_ms is None else args.end_ts_ms
    try:
        record = run_crypto_spot_paper_backtest(
            database_path=args.db_path,
            run_id=run_id,
            instrument_name=args.instrument,
            timeframe=args.timeframe,
            count=args.count,
            initial_cash=args.initial_cash,
            end_ts_ms=end_ts_ms,
            created_at=now_seconds,
        )
    except (ValueError, MarketDataError, OSError, sqlite3.Error) as exc:
        print(json.dumps({"status": "error", "message": str(exc)}), file=sys.stderr)
        return 2

    result = record.result
    output = {
        "status": "paper_backtest_completed",
        "run_id": record.run_id,
        "instrument": record.instrument,
        "timeframe": record.timeframe,
        "candle_count": record.candle_count,
        "candles_sha256": record.candles_sha256,
        "initial_cash": result.initial_cash,
        "final_equity": result.final_equity,
        "total_return_fraction": result.total_return_fraction,
        "max_drawdown_fraction": result.max_drawdown_fraction,
        "trade_count": result.trade_count,
        "win_rate_fraction": result.win_rate_fraction,
        "gross_pnl": result.gross_pnl,
        "fees_paid": result.fees_paid,
        "net_pnl": result.net_pnl,
        "execution_enabled": False,
        "notice": "Research simulation only. No account was accessed and no orders were placed.",
    }
    print(json.dumps(output, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
