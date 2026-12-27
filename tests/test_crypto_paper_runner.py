import sqlite3

import pytest

from atlas_trading.paper_ledger import get_paper_backtest
from atlas_trading.paper_runner import run_crypto_spot_paper_backtest
from atlas_trading.research import Candle, StrategyConfig


class FakeProvider:
    def __init__(self, candles):
        self.candles = tuple(candles)
        self.calls = []

    def fetch_completed_candles(self, **kwargs):
        self.calls.append(kwargs)
        return self.candles


def candles(count=30, *, gap_at=None):
    rows = []
    start = 1_700_000_000
    for index in range(count):
        timestamp = start + index * 60
        if gap_at is not None and index >= gap_at:
            timestamp += 60
        close = 100 + index * 0.1
        rows.append(Candle(timestamp, close, close + 1, close - 1, close, 10 + index))
    return rows


def run(provider, path, **overrides):
    args = {
        "database_path": str(path),
        "run_id": "paper-run-001",
        "instrument_name": "BTC_USD",
        "timeframe": "1m",
        "count": 30,
        "initial_cash": 1_000,
        "end_ts_ms": 1_700_100_000_000,
        "created_at": 1_700_100_000,
        "config": StrategyConfig(),
        "provider": provider,
    }
    args.update(overrides)
    return run_crypto_spot_paper_backtest(**args)


def test_runner_fetches_public_data_runs_simulation_and_persists_provenance(tmp_path):
    provider = FakeProvider(candles())
    db_path = tmp_path / "paper.sqlite"
    result = run(provider, db_path)
    assert result.execution_enabled is False
    assert result.instrument == "BTC_USD"
    assert result.timeframe == "1m"
    assert result.candle_count == 30
    assert len(result.candles_sha256) == 64
    assert provider.calls == [{
        "instrument_name": "BTC_USD",
        "timeframe": "1m",
        "count": 30,
        "end_ts_ms": 1_700_100_000_000,
    }]
    db = sqlite3.connect(db_path)
    saved = get_paper_backtest(db, "paper-run-001")
    db.close()
    assert saved is not None
    assert saved["candles_sha256"] == result.candles_sha256
    assert saved["data_source"] == "crypto.com-exchange-public"
    assert saved["result"]["execution_enabled"] is False


def test_runner_rejects_gaps_before_creating_ledger(tmp_path):
    provider = FakeProvider(candles(gap_at=15))
    db_path = tmp_path / "must-not-exist.sqlite"
    with pytest.raises(ValueError, match="missing or irregular"):
        run(provider, db_path)
    assert not db_path.exists()


def test_runner_rejects_insufficient_history_before_creating_ledger(tmp_path):
    provider = FakeProvider(candles(10))
    db_path = tmp_path / "must-not-exist.sqlite"
    with pytest.raises(ValueError, match="completed candles"):
        run(provider, db_path)
    assert not db_path.exists()


def test_runner_validates_timeframe_cash_and_candle_count(tmp_path):
    provider = FakeProvider(candles())
    with pytest.raises(ValueError, match="Unsupported timeframe"):
        run(provider, tmp_path / "bad.sqlite", timeframe="3m")
    with pytest.raises(ValueError, match="initial_cash"):
        run(provider, tmp_path / "bad.sqlite", initial_cash=0)
    with pytest.raises(ValueError, match="count"):
        run(provider, tmp_path / "bad.sqlite", count=501)
    assert provider.calls == []
