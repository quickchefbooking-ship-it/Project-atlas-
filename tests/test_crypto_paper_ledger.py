import sqlite3

import pytest

from atlas_trading.paper_backtest import BacktestResult, PaperTrade
from atlas_trading.paper_ledger import (
    PaperLedgerConflict,
    PaperLedgerError,
    get_paper_backtest,
    initialize_paper_ledger,
    record_paper_backtest,
)
from atlas_trading.research import Candle, StrategyConfig


def sample_candles():
    return [
        Candle(1, 100, 102, 99, 101, 10),
        Candle(2, 101, 103, 100, 102, 11),
        Candle(3, 102, 104, 101, 103, 12),
    ]


def sample_result(*, execution_enabled=False):
    trade = PaperTrade(
        entry_timestamp=2, exit_timestamp=3, quantity=1,
        entry_price=100, exit_price=110, gross_pnl=10,
        fees_paid=2, net_pnl=8, exit_reason="target",
    )
    return BacktestResult(
        initial_cash=1_000, final_equity=1_008,
        total_return_fraction=0.008, max_drawdown_fraction=0,
        trade_count=1, winning_trades=1, losing_trades=0,
        win_rate_fraction=1, gross_pnl=10, fees_paid=2, net_pnl=8,
        trades=(trade,), equity_curve=((1, 1_000), (2, 1_000), (3, 1_008)),
        execution_enabled=execution_enabled,
    )


def setup_db():
    db = sqlite3.connect(":memory:")
    initialize_paper_ledger(db)
    return db


def record(db, *, run_id="run-001", result=None):
    return record_paper_backtest(
        db, run_id=run_id, strategy_name="ema-atr-spot",
        strategy_version="1.0.0", data_source="crypto.com-exchange-public",
        instrument="BTC_USD", timeframe="1m", candles=sample_candles(),
        config=StrategyConfig(), result=result or sample_result(), created_at=1_700_000_000,
    )


def test_records_reproducible_run_and_trade_rows():
    db = setup_db()
    digest = record(db)
    saved = get_paper_backtest(db, "run-001")
    assert len(digest) == 64
    assert saved["candles_sha256"] == digest
    assert saved["instrument"] == "BTC_USD"
    assert saved["result"]["execution_enabled"] is False
    assert saved["result"]["net_pnl"] == 8
    assert len(saved["trades"]) == 1
    assert saved["trades"][0]["exit_reason"] == "target"


def test_duplicate_run_id_is_rejected_without_duplicate_trade_rows():
    db = setup_db()
    record(db)
    with pytest.raises(PaperLedgerConflict):
        record(db)
    assert db.execute("SELECT COUNT(*) FROM atlas_paper_backtest_runs").fetchone()[0] == 1
    assert db.execute("SELECT COUNT(*) FROM atlas_paper_backtest_trades").fetchone()[0] == 1


def test_runs_and_trades_are_append_only():
    db = setup_db()
    record(db)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("UPDATE atlas_paper_backtest_runs SET net_pnl=999 WHERE run_id='run-001'")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("DELETE FROM atlas_paper_backtest_runs WHERE run_id='run-001'")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("UPDATE atlas_paper_backtest_trades SET net_pnl=999 WHERE run_id='run-001'")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("DELETE FROM atlas_paper_backtest_trades WHERE run_id='run-001'")


def test_rejects_result_that_claims_execution_enabled():
    db = setup_db()
    with pytest.raises(PaperLedgerError, match="non-executing"):
        record(db, result=sample_result(execution_enabled=True))
    assert db.execute("SELECT COUNT(*) FROM atlas_paper_backtest_runs").fetchone()[0] == 0


def test_rejects_summary_that_does_not_reconcile_to_trades():
    db = setup_db()
    result = sample_result()
    invalid = BacktestResult(
        initial_cash=result.initial_cash, final_equity=result.final_equity,
        total_return_fraction=result.total_return_fraction,
        max_drawdown_fraction=result.max_drawdown_fraction,
        trade_count=result.trade_count, winning_trades=result.winning_trades,
        losing_trades=result.losing_trades, win_rate_fraction=result.win_rate_fraction,
        gross_pnl=999, fees_paid=result.fees_paid, net_pnl=result.net_pnl,
        trades=result.trades, equity_curve=result.equity_curve,
    )
    with pytest.raises(PaperLedgerError, match="does not reconcile"):
        record(db, result=invalid)
    assert db.execute("SELECT COUNT(*) FROM atlas_paper_backtest_runs").fetchone()[0] == 0


def test_rejects_invalid_provenance_and_non_monotonic_candles():
    db = setup_db()
    with pytest.raises(PaperLedgerError, match="data_source"):
        record_paper_backtest(
            db, run_id="run", strategy_name="s", strategy_version="1",
            data_source="", instrument="BTC_USD", timeframe="1m",
            candles=sample_candles(), config=StrategyConfig(),
            result=sample_result(), created_at=1,
        )
    candles = [sample_candles()[0], sample_candles()[0]]
    with pytest.raises(PaperLedgerError, match="strictly increasing"):
        record_paper_backtest(
            db, run_id="run", strategy_name="s", strategy_version="1",
            data_source="source", instrument="BTC_USD", timeframe="1m",
            candles=candles, config=StrategyConfig(),
            result=sample_result(), created_at=1,
        )


def test_unknown_run_returns_none():
    db = setup_db()
    assert get_paper_backtest(db, "missing") is None


def test_rejects_equity_or_return_metrics_that_do_not_reconcile():
    db = setup_db()
    result = sample_result()
    invalid = BacktestResult(
        initial_cash=result.initial_cash, final_equity=1_500,
        total_return_fraction=result.total_return_fraction,
        max_drawdown_fraction=result.max_drawdown_fraction,
        trade_count=result.trade_count, winning_trades=result.winning_trades,
        losing_trades=result.losing_trades, win_rate_fraction=result.win_rate_fraction,
        gross_pnl=result.gross_pnl, fees_paid=result.fees_paid, net_pnl=result.net_pnl,
        trades=result.trades, equity_curve=result.equity_curve,
    )
    with pytest.raises(PaperLedgerError, match="do not reconcile"):
        record(db, result=invalid)
    assert db.execute("SELECT COUNT(*) FROM atlas_paper_backtest_runs").fetchone()[0] == 0
