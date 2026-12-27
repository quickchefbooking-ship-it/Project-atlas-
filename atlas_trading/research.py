"""Deterministic long-only signal and position-risk calculations.

Research-only: accepts supplied market candles and returns signal proposals.
No exchange connection, credentials, network calls, or order placement.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Sequence


class SignalAction(str, Enum):
    BUY = "buy"
    EXIT = "exit"
    HOLD = "hold"
    REJECT = "reject"


@dataclass(frozen=True)
class Candle:
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float

    def __post_init__(self) -> None:
        if isinstance(self.timestamp, bool) or not isinstance(self.timestamp, int) or self.timestamp < 0:
            raise ValueError("timestamp must be a non-negative integer.")
        values = (self.open, self.high, self.low, self.close, self.volume)
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in values):
            raise ValueError("Candle values must be finite numbers.")
        if min(self.open, self.high, self.low, self.close) <= 0:
            raise ValueError("OHLC prices must be positive.")
        if self.volume < 0:
            raise ValueError("volume cannot be negative.")
        if self.high < max(self.open, self.close, self.low):
            raise ValueError("high must be the greatest OHLC value.")
        if self.low > min(self.open, self.close, self.high):
            raise ValueError("low must be the smallest OHLC value.")


@dataclass(frozen=True)
class StrategyConfig:
    fast_period: int = 9
    slow_period: int = 21
    atr_period: int = 14
    stop_atr_multiple: float = 2.0
    reward_multiple: float = 2.5
    max_risk_fraction: float = 0.005
    max_allocation_fraction: float = 0.10
    taker_fee_bps: float = 40.0
    slippage_bps: float = 10.0
    min_net_reward_bps: float = 30.0

    def __post_init__(self) -> None:
        for name in ("fast_period", "slow_period", "atr_period"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 2:
                raise ValueError(f"{name} must be an integer of at least 2.")
        if self.fast_period >= self.slow_period:
            raise ValueError("fast_period must be smaller than slow_period.")
        for name in ("stop_atr_multiple", "reward_multiple", "max_risk_fraction", "max_allocation_fraction"):
            value = getattr(self, name)
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be positive and finite.")
        if self.max_risk_fraction > 0.02:
            raise ValueError("max_risk_fraction cannot exceed 2%.")
        if self.max_allocation_fraction > 1:
            raise ValueError("max_allocation_fraction cannot exceed 100%.")
        for name in ("taker_fee_bps", "slippage_bps", "min_net_reward_bps"):
            value = getattr(self, name)
            if not math.isfinite(value) or value < 0 or value > 500:
                raise ValueError(f"{name} must be between 0 and 500 basis points.")


@dataclass(frozen=True)
class RiskAssessment:
    accepted: bool
    reason: str
    quantity: float = 0.0
    entry_reference: float = 0.0
    stop_reference: float = 0.0
    target_reference: float = 0.0
    risk_budget_quote: float = 0.0
    estimated_round_trip_cost_quote: float = 0.0
    estimated_net_reward_bps: float = 0.0


@dataclass(frozen=True)
class StrategySignal:
    action: SignalAction
    reason: str
    timestamp: int | None = None
    risk: RiskAssessment | None = None


def _ema(values: Sequence[float], period: int) -> list[float | None]:
    """SMA-seeded EMA aligned to input indices; no future observations used."""
    if len(values) < period:
        return [None] * len(values)
    result: list[float | None] = [None] * len(values)
    seed = sum(values[:period]) / period
    result[period - 1] = seed
    alpha = 2.0 / (period + 1.0)
    previous = seed
    for index in range(period, len(values)):
        previous = values[index] * alpha + previous * (1.0 - alpha)
        result[index] = previous
    return result


def _atr(candles: Sequence[Candle], period: int) -> float | None:
    if len(candles) < period:
        return None
    true_ranges: list[float] = []
    for index, candle in enumerate(candles):
        if index == 0:
            true_ranges.append(candle.high - candle.low)
        else:
            previous_close = candles[index - 1].close
            true_ranges.append(max(candle.high - candle.low, abs(candle.high - previous_close), abs(candle.low - previous_close)))
    return sum(true_ranges[-period:]) / period


def assess_long_risk(*, entry_price: float, atr: float, account_equity: float, config: StrategyConfig) -> RiskAssessment:
    """Size a hypothetical spot-long position under fixed risk and allocation caps."""
    for value, label in ((entry_price, "entry_price"), (atr, "atr"), (account_equity, "account_equity")):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{label} must be positive and finite.")
    stop_distance = atr * config.stop_atr_multiple
    if stop_distance >= entry_price:
        return RiskAssessment(False, "Stop distance is not smaller than entry price.")
    stop = entry_price - stop_distance
    target = entry_price + stop_distance * config.reward_multiple
    risk_budget = account_equity * config.max_risk_fraction
    quantity = min(risk_budget / stop_distance, account_equity * config.max_allocation_fraction / entry_price)
    if not math.isfinite(quantity) or quantity <= 0:
        return RiskAssessment(False, "Calculated position size is not positive and finite.")
    round_trip_cost = quantity * entry_price * (2.0 * (config.taker_fee_bps + config.slippage_bps) / 10_000.0)
    gross_reward = quantity * (target - entry_price)
    net_reward_bps = (gross_reward - round_trip_cost) / (quantity * entry_price) * 10_000.0
    if net_reward_bps < config.min_net_reward_bps:
        return RiskAssessment(False, "Estimated reward after fees and slippage is below the configured minimum.", risk_budget_quote=risk_budget, estimated_round_trip_cost_quote=round_trip_cost, estimated_net_reward_bps=net_reward_bps)
    return RiskAssessment(True, "Hypothetical spot-long sizing passed configured risk and cost checks.", quantity, entry_price, stop, target, risk_budget, round_trip_cost, net_reward_bps)


def generate_signal(candles: Sequence[Candle], *, account_equity: float, config: StrategyConfig = StrategyConfig()) -> StrategySignal:
    """Generate a closed-candle EMA crossover proposal; never creates an order."""
    if not isinstance(candles, (list, tuple)) or any(not isinstance(c, Candle) for c in candles):
        raise ValueError("candles must be a list or tuple of validated Candle values.")
    if any(candles[i].timestamp >= candles[i + 1].timestamp for i in range(len(candles) - 1)):
        raise ValueError("candle timestamps must be strictly increasing.")
    minimum = max(config.slow_period + 1, config.atr_period)
    if len(candles) < minimum:
        return StrategySignal(SignalAction.HOLD, f"Need at least {minimum} completed candles.")
    closes = [c.close for c in candles]
    fast, slow = _ema(closes, config.fast_period), _ema(closes, config.slow_period)
    index, previous = len(candles) - 1, len(candles) - 2
    if any(series[pos] is None for series in (fast, slow) for pos in (previous, index)):
        return StrategySignal(SignalAction.HOLD, "Moving averages are not yet initialized.", candles[-1].timestamp)
    crossed_up = fast[previous] <= slow[previous] and fast[index] > slow[index]
    crossed_down = fast[previous] >= slow[previous] and fast[index] < slow[index]
    if crossed_down:
        return StrategySignal(SignalAction.EXIT, "Fast EMA crossed below slow EMA; review any existing spot position.", candles[-1].timestamp)
    if not crossed_up:
        return StrategySignal(SignalAction.HOLD, "No new bullish EMA crossover.", candles[-1].timestamp)
    atr = _atr(candles, config.atr_period)
    if atr is None or atr <= 0:
        return StrategySignal(SignalAction.REJECT, "ATR is unavailable or non-positive.", candles[-1].timestamp)
    risk = assess_long_risk(entry_price=candles[-1].close, atr=atr, account_equity=account_equity, config=config)
    if not risk.accepted:
        return StrategySignal(SignalAction.REJECT, risk.reason, candles[-1].timestamp, risk)
    return StrategySignal(SignalAction.BUY, "Bullish EMA crossover passed preliminary risk checks; proposal only.", candles[-1].timestamp, risk)
