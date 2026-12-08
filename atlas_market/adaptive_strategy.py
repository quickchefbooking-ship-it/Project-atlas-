"""Deterministic, research-only adaptive regime evaluation for validated OHLCV.

This module is deliberately pure: it does not fetch data, persist state, create
orders, connect to brokers, or enable execution. Every result retains the
source/quality metadata of the candles used to produce it.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from .market_data import Instrument, MarketDataValidationError, OHLCVBar, validate_series


@dataclass(frozen=True)
class AdaptiveStrategyConfig:
    """Bounded indicator windows and asset-neutral percentage thresholds."""

    fast_window: int = 3
    slow_window: int = 8
    momentum_window: int = 5
    trend_threshold: Decimal = Decimal("0.005")
    momentum_threshold: Decimal = Decimal("0.002")
    high_volatility_threshold: Decimal = Decimal("0.04")

    def __post_init__(self) -> None:
        for name in ("fast_window", "slow_window", "momentum_window"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 500:
                raise MarketDataValidationError(f"{name} must be an integer from 1 to 500")
        if self.fast_window >= self.slow_window:
            raise MarketDataValidationError("fast_window must be smaller than slow_window")

        for name in ("trend_threshold", "momentum_threshold", "high_volatility_threshold"):
            value = getattr(self, name)
            if isinstance(value, bool):
                raise MarketDataValidationError(f"{name} must be a finite positive Decimal")
            try:
                decimal_value = value if isinstance(value, Decimal) else Decimal(str(value))
            except (InvalidOperation, ValueError, TypeError):
                raise MarketDataValidationError(f"{name} must be a finite positive Decimal") from None
            if not decimal_value.is_finite() or decimal_value <= 0:
                raise MarketDataValidationError(f"{name} must be a finite positive Decimal")
            object.__setattr__(self, name, decimal_value)


@dataclass(frozen=True)
class AdaptiveStrategyResult:
    """Reproducible market-regime assessment; never an order or trade instruction."""

    instrument_id: str | None
    asset_class: str | None
    interval: str | None
    source_id: str | None
    source_version: str | None
    data_status: str | None
    as_of: str | None
    bars_used: int
    regime: str
    policy: str
    fast_sma: Decimal | None
    slow_sma: Decimal | None
    trend_spread: Decimal | None
    momentum: Decimal | None
    average_range_pct: Decimal | None
    research_only: bool = True
    execution_enabled: bool = False


def _mean(values: Sequence[Decimal]) -> Decimal:
    if not values:
        raise MarketDataValidationError("cannot calculate an indicator without values")
    return sum(values, Decimal("0")) / Decimal(len(values))


def _empty_result() -> AdaptiveStrategyResult:
    return AdaptiveStrategyResult(
        instrument_id=None,
        asset_class=None,
        interval=None,
        source_id=None,
        source_version=None,
        data_status=None,
        as_of=None,
        bars_used=0,
        regime="insufficient_data",
        policy="observe",
        fast_sma=None,
        slow_sma=None,
        trend_spread=None,
        momentum=None,
        average_range_pct=None,
    )


def evaluate_adaptive_strategy(
    bars: Sequence[OHLCVBar],
    config: AdaptiveStrategyConfig = AdaptiveStrategyConfig(),
    *,
    instrument: Instrument | None = None,
) -> AdaptiveStrategyResult:
    """Classify a validated OHLCV series and select a research policy.

    Incomplete candles are excluded. Insufficient history returns an explicit
    observe/insufficient-data result. High volatility takes precedence over
    directional trend classification. All financial calculations use Decimal.
    """
    if not isinstance(bars, Sequence) or isinstance(bars, (str, bytes)):
        raise MarketDataValidationError("bars must be an ordered OHLCV sequence")
    if not isinstance(config, AdaptiveStrategyConfig):
        raise MarketDataValidationError("config must be an AdaptiveStrategyConfig")
    if instrument is not None and not isinstance(instrument, Instrument):
        raise MarketDataValidationError("instrument must be an Instrument or None")
    if not bars:
        return _empty_result()

    validated = validate_series(bars)
    completed = tuple(bar for bar in validated if bar.complete)
    first = validated[0]
    if instrument is not None:
        if instrument.instrument_id != first.instrument_id:
            raise MarketDataValidationError("instrument metadata does not match the OHLCV series")
        if any(bar.provenance.venue != instrument.venue for bar in validated):
            raise MarketDataValidationError("instrument venue does not match OHLCV provenance")
    latest = completed[-1] if completed else None
    source = (latest or first).provenance
    common = {
        "instrument_id": first.instrument_id,
        "asset_class": instrument.asset_class if instrument is not None else None,
        "interval": first.interval,
        "source_id": source.source_id,
        "source_version": source.source_version,
        "data_status": source.data_status,
        "as_of": latest.end_at.isoformat() if latest else None,
        "bars_used": len(completed),
    }

    if len(completed) < max(config.slow_window, config.momentum_window + 1):
        return AdaptiveStrategyResult(
            **common,
            regime="insufficient_data",
            policy="observe",
            fast_sma=None,
            slow_sma=None,
            trend_spread=None,
            momentum=None,
            average_range_pct=None,
        )

    sample = completed[-config.slow_window:]
    closes = tuple(bar.close for bar in completed)
    fast_sma = _mean(closes[-config.fast_window:])
    slow_sma = _mean(closes[-config.slow_window:])
    trend_spread = (fast_sma - slow_sma) / slow_sma
    reference_close = closes[-(config.momentum_window + 1)]
    momentum = (closes[-1] - reference_close) / reference_close
    average_range_pct = _mean(tuple(
        (bar.high - bar.low) / bar.close for bar in sample
    ))

    if average_range_pct >= config.high_volatility_threshold:
        regime, policy = "high_volatility", "risk_off"
    elif trend_spread >= config.trend_threshold and momentum >= config.momentum_threshold:
        regime, policy = "trending_up", "momentum_research"
    elif trend_spread <= -config.trend_threshold and momentum <= -config.momentum_threshold:
        regime, policy = "trending_down", "momentum_research"
    elif (
        abs(trend_spread) < config.trend_threshold
        and abs(momentum) < config.momentum_threshold
    ):
        regime, policy = "range_bound", "mean_reversion_research"
    else:
        regime, policy = "transition", "observe"

    return AdaptiveStrategyResult(
        **common,
        regime=regime,
        policy=policy,
        fast_sma=fast_sma,
        slow_sma=slow_sma,
        trend_spread=trend_spread,
        momentum=momentum,
        average_range_pct=average_range_pct,
    )
