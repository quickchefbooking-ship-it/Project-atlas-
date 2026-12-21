"""Append-only SQLite persistence for local spot paper-backtest results."""
from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
import math
import sqlite3
from typing import Any, Sequence

from .paper_backtest import BacktestResult
from .research import Candle, StrategyConfig


class PaperLedgerError(ValueError):
    """A paper-ledger request or record is invalid."""


class PaperLedgerConflict(PaperLedgerError):
    """A backtest run identifier already exists."""


def initialize_paper_ledger(db: sqlite3.Connection) -> None:
    """Create append-only paper backtest and trade tables."""
    if not isinstance(db, sqlite3.Connection):
        raise TypeError("A SQLite connection is required.")
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS atlas_paper_backtest_runs (
      run_id TEXT PRIMARY KEY,
      strategy_name TEXT NOT NULL,
      strategy_version TEXT NOT NULL,
      data_source TEXT NOT NULL,
      instrument TEXT NOT NULL,
      timeframe TEXT NOT NULL,
      first_candle_ts INTEGER NOT NULL,
      last_candle_ts INTEGER NOT NULL,
      candle_count INTEGER NOT NULL CHECK(candle_count >= 2),
      candles_sha256 TEXT NOT NULL,
      strategy_config_json TEXT NOT NULL,
      result_json TEXT NOT NULL,
      initial_cash REAL NOT NULL,
      final_equity REAL NOT NULL,
      total_return_fraction REAL NOT NULL,
      max_drawdown_fraction REAL NOT NULL,
      trade_count INTEGER NOT NULL CHECK(trade_count >= 0),
      gross_pnl REAL NOT NULL,
      fees_paid REAL NOT NULL,
      net_pnl REAL NOT NULL,
      created_at INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS atlas_paper_backtest_trades (
      run_id TEXT NOT NULL REFERENCES atlas_paper_backtest_runs(run_id) ON DELETE RESTRICT,
      trade_index INTEGER NOT NULL CHECK(trade_index >= 0),
      entry_timestamp INTEGER NOT NULL,
      exit_timestamp INTEGER NOT NULL,
      quantity REAL NOT NULL CHECK(quantity > 0),
      entry_price REAL NOT NULL CHECK(entry_price > 0),
      exit_price REAL NOT NULL CHECK(exit_price > 0),
      gross_pnl REAL NOT NULL,
      fees_paid REAL NOT NULL CHECK(fees_paid >= 0),
      net_pnl REAL NOT NULL,
      exit_reason TEXT NOT NULL,
      PRIMARY KEY(run_id, trade_index)
    );
    CREATE INDEX IF NOT EXISTS idx_atlas_paper_runs_created
      ON atlas_paper_backtest_runs(created_at DESC, run_id);
    CREATE TRIGGER IF NOT EXISTS atlas_paper_runs_no_update
      BEFORE UPDATE ON atlas_paper_backtest_runs
      BEGIN SELECT RAISE(ABORT, 'Paper backtest runs are append-only'); END;
    CREATE TRIGGER IF NOT EXISTS atlas_paper_runs_no_delete
      BEFORE DELETE ON atlas_paper_backtest_runs
      BEGIN SELECT RAISE(ABORT, 'Paper backtest runs are append-only'); END;
    CREATE TRIGGER IF NOT EXISTS atlas_paper_trades_no_update
      BEFORE UPDATE ON atlas_paper_backtest_trades
      BEGIN SELECT RAISE(ABORT, 'Paper backtest trades are append-only'); END;
    CREATE TRIGGER IF NOT EXISTS atlas_paper_trades_no_delete
      BEFORE DELETE ON atlas_paper_backtest_trades
      BEGIN SELECT RAISE(ABORT, 'Paper backtest trades are append-only'); END;
    """)


def _required_text(value: Any, field: str, max_length: int = 128) -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > max_length:
        raise PaperLedgerError(f"{field} must contain 1 to {max_length} characters.")
    return value.strip()


def _finite(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise PaperLedgerError(f"{field} must be a finite number.")
    return float(value)


def _canonical_candles(candles: Sequence[Candle]) -> tuple[str, str]:
    if not isinstance(candles, (list, tuple)) or len(candles) < 2 or any(not isinstance(c, Candle) for c in candles):
        raise PaperLedgerError("At least two validated candles are required.")
    if any(candles[i].timestamp >= candles[i + 1].timestamp for i in range(len(candles) - 1)):
        raise PaperLedgerError("Candle timestamps must be strictly increasing.")
    rows = [[c.timestamp, c.open, c.high, c.low, c.close, c.volume] for c in candles]
    canonical = json.dumps(rows, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return canonical, digest


def record_paper_backtest(
    db: sqlite3.Connection,
    *,
    run_id: str,
    strategy_name: str,
    strategy_version: str,
    data_source: str,
    instrument: str,
    timeframe: str,
    candles: Sequence[Candle],
    config: StrategyConfig,
    result: BacktestResult,
    created_at: int,
) -> str:
    """Atomically append a reproducible backtest summary and its trade rows."""
    if not isinstance(db, sqlite3.Connection):
        raise TypeError("A SQLite connection is required.")
    run_id = _required_text(run_id, "run_id")
    strategy_name = _required_text(strategy_name, "strategy_name")
    strategy_version = _required_text(strategy_version, "strategy_version")
    data_source = _required_text(data_source, "data_source")
    instrument = _required_text(instrument, "instrument")
    timeframe = _required_text(timeframe, "timeframe", 16)
    if isinstance(created_at, bool) or not isinstance(created_at, int) or created_at <= 0:
        raise PaperLedgerError("created_at must be a positive Unix timestamp.")
    if not isinstance(config, StrategyConfig) or not isinstance(result, BacktestResult):
        raise PaperLedgerError("Validated strategy config and backtest result are required.")
    if result.execution_enabled is not False:
        raise PaperLedgerError("Only non-executing paper backtest results can be recorded.")

    canonical_candles, digest = _canonical_candles(candles)
    del canonical_candles  # Hash is the compact provenance identifier.
    if result.trade_count != len(result.trades):
        raise PaperLedgerError("Backtest trade count does not match its trade ledger.")
    gross = sum(trade.gross_pnl for trade in result.trades)
    fees = sum(trade.fees_paid for trade in result.trades)
    net = sum(trade.net_pnl for trade in result.trades)
    if not (
        math.isclose(gross, result.gross_pnl, rel_tol=1e-9, abs_tol=1e-8)
        and math.isclose(fees, result.fees_paid, rel_tol=1e-9, abs_tol=1e-8)
        and math.isclose(net, result.net_pnl, rel_tol=1e-9, abs_tol=1e-8)
    ):
        raise PaperLedgerError("Backtest summary does not reconcile to its trade rows.")

    initial_cash = _finite(result.initial_cash, "initial_cash")
    final_equity = _finite(result.final_equity, "final_equity")
    total_return = _finite(result.total_return_fraction, "total_return_fraction")
    max_drawdown = _finite(result.max_drawdown_fraction, "max_drawdown_fraction")
    win_rate = _finite(result.win_rate_fraction, "win_rate_fraction")
    if initial_cash <= 0 or final_equity <= 0:
        raise PaperLedgerError("Backtest cash and final equity must be positive.")
    if not 0 <= max_drawdown <= 1 or not 0 <= win_rate <= 1:
        raise PaperLedgerError("Drawdown and win rate must be fractions between zero and one.")
    expected_wins = sum(trade.net_pnl > 0 for trade in result.trades)
    expected_losses = sum(trade.net_pnl < 0 for trade in result.trades)
    expected_win_rate = expected_wins / result.trade_count if result.trade_count else 0.0
    if (
        result.winning_trades != expected_wins
        or result.losing_trades != expected_losses
        or not math.isclose(win_rate, expected_win_rate, rel_tol=1e-9, abs_tol=1e-8)
        or not math.isclose(final_equity, initial_cash + net, rel_tol=1e-9, abs_tol=1e-7)
        or not math.isclose(total_return, (final_equity - initial_cash) / initial_cash, rel_tol=1e-9, abs_tol=1e-8)
    ):
        raise PaperLedgerError("Backtest equity and performance metrics do not reconcile.")

    config_json = json.dumps(asdict(config), sort_keys=True, separators=(",", ":"), allow_nan=False)
    result_payload = {
        "initial_cash": initial_cash,
        "final_equity": final_equity,
        "total_return_fraction": total_return,
        "max_drawdown_fraction": max_drawdown,
        "trade_count": result.trade_count,
        "winning_trades": result.winning_trades,
        "losing_trades": result.losing_trades,
        "win_rate_fraction": win_rate,
        "gross_pnl": _finite(result.gross_pnl, "gross_pnl"),
        "fees_paid": _finite(result.fees_paid, "fees_paid"),
        "net_pnl": _finite(result.net_pnl, "net_pnl"),
        "execution_enabled": False,
    }
    result_json = json.dumps(result_payload, sort_keys=True, separators=(",", ":"), allow_nan=False)

    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                """INSERT INTO atlas_paper_backtest_runs
                   (run_id,strategy_name,strategy_version,data_source,instrument,timeframe,
                    first_candle_ts,last_candle_ts,candle_count,candles_sha256,
                    strategy_config_json,result_json,initial_cash,final_equity,
                    total_return_fraction,max_drawdown_fraction,trade_count,gross_pnl,
                    fees_paid,net_pnl,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (run_id,strategy_name,strategy_version,data_source,instrument,timeframe,
                 candles[0].timestamp,candles[-1].timestamp,len(candles),digest,
                 config_json,result_json,result.initial_cash,result.final_equity,
                 result.total_return_fraction,result.max_drawdown_fraction,result.trade_count,
                 result.gross_pnl,result.fees_paid,result.net_pnl,created_at),
            )
            db.executemany(
                """INSERT INTO atlas_paper_backtest_trades
                   (run_id,trade_index,entry_timestamp,exit_timestamp,quantity,entry_price,
                    exit_price,gross_pnl,fees_paid,net_pnl,exit_reason)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                [(run_id,index,trade.entry_timestamp,trade.exit_timestamp,trade.quantity,
                  trade.entry_price,trade.exit_price,trade.gross_pnl,trade.fees_paid,
                  trade.net_pnl,trade.exit_reason) for index,trade in enumerate(result.trades)],
            )
    except sqlite3.IntegrityError:
        raise PaperLedgerConflict("Paper backtest run already exists or failed integrity checks.") from None
    return digest


def get_paper_backtest(db: sqlite3.Connection, run_id: str) -> dict[str, Any] | None:
    """Read one stored backtest and its ordered immutable trade rows."""
    run_id = _required_text(run_id, "run_id")
    db.row_factory = sqlite3.Row
    row = db.execute("SELECT * FROM atlas_paper_backtest_runs WHERE run_id=?", (run_id,)).fetchone()
    if row is None:
        return None
    result = dict(row)
    result["strategy_config"] = json.loads(result.pop("strategy_config_json"))
    result["result"] = json.loads(result.pop("result_json"))
    result["trades"] = [
        dict(trade) for trade in db.execute(
            "SELECT trade_index,entry_timestamp,exit_timestamp,quantity,entry_price,exit_price,gross_pnl,fees_paid,net_pnl,exit_reason FROM atlas_paper_backtest_trades WHERE run_id=? ORDER BY trade_index",
            (run_id,),
        ).fetchall()
    ]
    return result
