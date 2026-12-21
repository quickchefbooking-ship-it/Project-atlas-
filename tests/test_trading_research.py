import pytest

from atlas_trading.research import Candle, SignalAction, StrategyConfig, assess_long_risk, generate_signal


def candle(ts, close, spread=0.5, volume=10):
    return Candle(ts, close, close + spread, close - spread, close, volume)


def test_candle_rejects_invalid_ohlc_and_non_finite_values():
    with pytest.raises(ValueError):
        Candle(1, 10, 9, 8, 10, 1)
    with pytest.raises(ValueError):
        Candle(1, 10, float("nan"), 9, 10, 1)


def test_config_rejects_unsafe_risk_fraction_and_bad_periods():
    with pytest.raises(ValueError):
        StrategyConfig(max_risk_fraction=0.03)
    with pytest.raises(ValueError):
        StrategyConfig(fast_period=21, slow_period=21)


def test_insufficient_history_holds_without_a_trade_proposal():
    result = generate_signal([candle(i, 100 + i) for i in range(10)], account_equity=1_000)
    assert result.action is SignalAction.HOLD
    assert "Need at least" in result.reason


def test_timestamps_must_be_strictly_increasing():
    with pytest.raises(ValueError, match="strictly increasing"):
        generate_signal([candle(2, 10), candle(2, 11)], account_equity=1_000)


def test_long_risk_sizing_obeys_risk_and_allocation_caps():
    config = StrategyConfig(fast_period=2, slow_period=3, atr_period=3, max_risk_fraction=0.005, max_allocation_fraction=0.10)
    risk = assess_long_risk(entry_price=100, atr=2, account_equity=10_000, config=config)
    assert risk.accepted
    assert risk.quantity * (risk.entry_reference - risk.stop_reference) <= 50.000001
    assert risk.quantity * risk.entry_reference <= 1_000.000001
    assert risk.estimated_round_trip_cost_quote > 0


def test_cost_filter_rejects_strategy_when_fees_and_slippage_erase_edge():
    config = StrategyConfig(fast_period=2, slow_period=3, atr_period=3, taker_fee_bps=200, slippage_bps=100, min_net_reward_bps=100)
    risk = assess_long_risk(entry_price=100, atr=0.1, account_equity=1_000, config=config)
    assert not risk.accepted
    assert "fees and slippage" in risk.reason


def test_extreme_atr_rejects_invalid_spot_stop_distance():
    risk = assess_long_risk(entry_price=10, atr=9, account_equity=1_000, config=StrategyConfig())
    assert not risk.accepted
    assert "Stop distance" in risk.reason


def test_bullish_crossover_returns_proposal_not_execution():
    closes = [10, 9, 8, 7, 8, 10, 12, 14]
    candles = [candle(i, price, spread=0.2) for i, price in enumerate(closes)]
    config = StrategyConfig(fast_period=2, slow_period=3, atr_period=3, taker_fee_bps=1, slippage_bps=1, min_net_reward_bps=1)
    result = generate_signal(candles, account_equity=5_000, config=config)
    assert result.action is SignalAction.BUY
    assert result.risk is not None and result.risk.accepted
    assert "proposal only" in result.reason


def test_bearish_crossover_is_exit_review_not_short_signal():
    closes = [7, 8, 9, 10, 9, 7, 5]
    candles = [candle(i, price) for i, price in enumerate(closes)]
    config = StrategyConfig(fast_period=2, slow_period=3, atr_period=3)
    result = generate_signal(candles, account_equity=5_000, config=config)
    assert result.action is SignalAction.EXIT
    assert "existing spot position" in result.reason
