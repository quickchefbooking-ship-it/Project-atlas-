"""Compose public spot candles, local backtest and append-only paper ledger."""
from __future__ import annotations

from dataclasses import dataclass
import math
import sqlite3
from typing import Any

from .crypto_com_exchange_market_data import (
    CryptoComExchangePublicMarketData,
    TIMEFRAME_MS,
)
from .paper_backtest import BacktestResult, run_spot_paper_backtest
from .paper_ledger import initialize_paper_ledger, record_paper_backtest
from .research import StrategyConfig


@dataclass(frozen=True)
class PaperRunRecord:
    run_id: str
    instrument: str
    timeframe: str
    candle_count: int
    candles_sha256: str
    result: BacktestResult
    execution_enabled: bool = False


def run_crypto_spot_paper_backtest(
    *,
    database_path: str,
    run_id: str,
    instrument_name: str,
    timeframe: str,
    count: int,
    initial_cash: float,
    end_ts_ms: int,
    created_at: int,
    config: StrategyConfig = StrategyConfig(),
    provider: Any | None = None,
) -> PaperRunRecord:
    """Fetch public spot OHLCV, simulate it, then persist a reproducible run.

    The only external operation is unauthenticated public market-data GET.
    The only write is a local SQLite paper-results ledger. No account or order
    API is available through this function.
    """
    if not isinstance(database_path, str) or not database_path.strip():
        raise ValueError("database_path must be an explicit non-empty path.")
    if not isinstance(config, StrategyConfig):
        raise TypeError("A validated StrategyConfig is required.")
    if timeframe not in TIMEFRAME_MS:
        raise ValueError("Unsupported timeframe.")
    if isinstance(count, bool) or not isinstance(count, int) or not 2 <= count <= 500:
        raise ValueError("count must be between 2 and 500.")
    if isinstance(initial_cash, bool) or not isinstance(initial_cash, (int, float)) or not math.isfinite(initial_cash) or initial_cash <= 0:
        raise ValueError("initial_cash must be positive and finite.")
    if isinstance(end_ts_ms, bool) or not isinstance(end_ts_ms, int) or end_ts_ms <= 0:
        raise ValueError("end_ts_ms must be a positive Unix timestamp in milliseconds.")
    if isinstance(created_at, bool) or not isinstance(created_at, int) or created_at <= 0:
        raise ValueError("created_at must be a positive Unix timestamp.")

    source = provider or CryptoComExchangePublicMarketData()
    candles = source.fetch_completed_candles(
        instrument_name=instrument_name,
        timeframe=timeframe,
        count=count,
        end_ts_ms=end_ts_ms,
    )
    minimum = max(config.slow_period + 1, config.atr_period, 2)
    if len(candles) < minimum:
        raise ValueError(f"At least {minimum} completed candles are required for this strategy.")
    interval_seconds = TIMEFRAME_MS[timeframe] // 1000
    result = run_spot_paper_backtest(
        candles,
        initial_cash=float(initial_cash),
        config=config,
        expected_interval_seconds=interval_seconds,
    )

    connection = sqlite3.connect(database_path, timeout=5)
    try:
        initialize_paper_ledger(connection)
        digest = record_paper_backtest(
            connection,
            run_id=run_id,
            strategy_name="ema_atr_spot",
            strategy_version="1.0.0",
            data_source="crypto.com-exchange-public",
            instrument=instrument_name,
            timeframe=timeframe,
            candles=candles,
            config=config,
            result=result,
            created_at=created_at,
        )
        connection.commit()
    finally:
        connection.close()

    return PaperRunRecord(
        run_id=run_id,
        instrument=instrument_name,
        timeframe=timeframe,
        candle_count=len(candles),
        candles_sha256=digest,
        result=result,
        execution_enabled=False,
    )
