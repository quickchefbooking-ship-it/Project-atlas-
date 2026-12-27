import pytest

import atlas_trading.paper_backtest as backtest
from atlas_trading.paper_backtest import run_spot_paper_backtest
from atlas_trading.research import Candle, SignalAction, StrategyConfig, StrategySignal


def candle(ts, open_price=100, high=101, low=99, close=100):
    return Candle(ts, open_price, high, low, close, 10)


def config():
    return StrategyConfig(
        fast_period=2, slow_period=3, atr_period=2,
        max_risk_fraction=0.005, max_allocation_fraction=0.10,
        taker_fee_bps=0, slippage_bps=0, min_net_reward_bps=0,
    )


def signals(monkeypatch, mapping):
    seen_lengths = []

    def fake_generate(candles, *, account_equity, config):
        seen_lengths.append(len(candles))
        return mapping.get(len(candles), StrategySignal(SignalAction.HOLD, "hold"))

    monkeypatch.setattr(backtest, "generate_signal", fake_generate)
    return seen_lengths


def test_paper_backtest_enters_next_open_and_force_closes_at_end(monkeypatch):
    seen = signals(monkeypatch, {2: StrategySignal(SignalAction.BUY, "buy")})
    candles = [
        candle(1, 100, 101, 99, 100),
        candle(2, 100, 101, 99, 100),
        candle(3, 100, 102, 99, 101),
        candle(4, 104, 106, 103, 105),
    ]
    result = run_spot_paper_backtest(candles, initial_cash=10_000, config=config())
    assert result.trade_count == 1
    assert result.trades[0].entry_timestamp == 3
    assert result.trades[0].exit_timestamp == 4
    assert result.trades[0].exit_reason == "end_of_test"
    assert result.final_equity == pytest.approx(10_050)
    assert result.net_pnl == pytest.approx(50)
    assert result.execution_enabled is False
    assert seen == [1, 2, 3]


def test_stop_wins_when_stop_and_target_are_both_touched(monkeypatch):
    signals(monkeypatch, {2: StrategySignal(SignalAction.BUY, "buy")})
    candles = [
        candle(1, 100, 101, 99, 100),
        candle(2, 100, 101, 99, 100),
        candle(3, 100, 120, 90, 105),
        candle(4, 100, 101, 99, 100),
    ]
    result = run_spot_paper_backtest(candles, initial_cash=10_000, config=config())
    assert result.trade_count == 1
    assert result.trades[0].exit_reason == "stop"
    assert result.trades[0].exit_price == pytest.approx(96)
    assert result.net_pnl < 0


def test_strategy_exit_is_filled_at_following_open(monkeypatch):
    signals(monkeypatch, {
        2: StrategySignal(SignalAction.BUY, "buy"),
        3: StrategySignal(SignalAction.EXIT, "exit"),
    })
    candles = [
        candle(1, 100, 101, 99, 100),
        candle(2, 100, 101, 99, 100),
        candle(3, 100, 102, 99, 101),
        candle(4, 102, 103, 101, 102),
    ]
    result = run_spot_paper_backtest(candles, initial_cash=10_000, config=config())
    assert result.trade_count == 1
    assert result.trades[0].exit_reason == "strategy_exit"
    assert result.trades[0].exit_price == pytest.approx(102)


def test_no_signals_returns_flat_result():
    candles = [candle(1), candle(2), candle(3)]
    result = run_spot_paper_backtest(candles, initial_cash=1_000, config=config())
    assert result.trade_count == 0
    assert result.final_equity == pytest.approx(1_000)
    assert result.win_rate_fraction == 0
    assert result.max_drawdown_fraction == 0


def test_rejects_irregular_candle_series_when_interval_is_declared():
    candles = [candle(1), candle(61), candle(181)]
    with pytest.raises(ValueError, match="missing or irregular"):
        run_spot_paper_backtest(
            candles, initial_cash=1_000, config=config(),
            expected_interval_seconds=60,
        )


def test_rejects_non_increasing_timestamps_and_invalid_cash():
    with pytest.raises(ValueError, match="strictly increasing"):
        run_spot_paper_backtest([candle(1), candle(1)], initial_cash=1_000)
    with pytest.raises(ValueError, match="initial_cash"):
        run_spot_paper_backtest([candle(1), candle(2)], initial_cash=0)
