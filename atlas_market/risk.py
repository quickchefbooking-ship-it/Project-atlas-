"""Fail-closed pre-trade risk evaluation for internal paper trading only.

This module evaluates proposed simulated orders but never submits or fills
orders. Live broker execution is deliberately absent.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from .market_data import Instrument, MarketDataProvenance, MarketDataValidationError


def _decimal(value: object, name: str, *, allow_zero: bool = False) -> Decimal:
    if isinstance(value, bool):
        raise MarketDataValidationError(f"{name} must be a finite Decimal")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise MarketDataValidationError(f"{name} must be a finite Decimal") from None
    if not result.is_finite() or (result < 0 if allow_zero else result <= 0):
        qualifier = "non-negative" if allow_zero else "positive"
        raise MarketDataValidationError(f"{name} must be finite and {qualifier}")
    return result


def _aware_utc(value: datetime, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise MarketDataValidationError(f"{name} must be timezone-aware")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True)
class PaperRiskConfig:
    max_order_notional: Decimal = Decimal("2000")
    max_position_fraction: Decimal = Decimal("0.20")
    max_asset_class_fraction: Decimal = Decimal("0.50")
    max_portfolio_gross_fraction: Decimal = Decimal("0.80")
    max_daily_loss_fraction: Decimal = Decimal("0.02")
    max_drawdown_fraction: Decimal = Decimal("0.10")
    max_market_data_age_seconds: int = 300

    def __post_init__(self) -> None:
        object.__setattr__(self, "max_order_notional", _decimal(self.max_order_notional, "max_order_notional"))
        for name in (
            "max_position_fraction",
            "max_asset_class_fraction",
            "max_portfolio_gross_fraction",
            "max_daily_loss_fraction",
            "max_drawdown_fraction",
        ):
            value = _decimal(getattr(self, name), name)
            if value > 1:
                raise MarketDataValidationError(f"{name} must not exceed 1")
            object.__setattr__(self, name, value)
        age = self.max_market_data_age_seconds
        if isinstance(age, bool) or not isinstance(age, int) or not 1 <= age <= 86400:
            raise MarketDataValidationError("max_market_data_age_seconds must be from 1 to 86400")


@dataclass(frozen=True)
class PaperPosition:
    instrument: Instrument
    quantity: Decimal
    market_value: Decimal

    def __post_init__(self) -> None:
        if not isinstance(self.instrument, Instrument):
            raise MarketDataValidationError("position instrument must be an Instrument")
        object.__setattr__(self, "quantity", _decimal(self.quantity, "position quantity"))
        object.__setattr__(self, "market_value", _decimal(self.market_value, "position market_value"))


@dataclass(frozen=True)
class PaperPortfolioSnapshot:
    cash: Decimal
    equity: Decimal
    peak_equity: Decimal
    daily_pnl: Decimal
    positions: tuple[PaperPosition, ...] = ()
    kill_switch_active: bool = False
    seen_idempotency_keys: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        cash = _decimal(self.cash, "cash", allow_zero=True)
        equity = _decimal(self.equity, "equity")
        peak = _decimal(self.peak_equity, "peak_equity")
        if isinstance(self.daily_pnl, bool):
            raise MarketDataValidationError("daily_pnl must be a finite Decimal")
        try:
            daily_pnl = self.daily_pnl if isinstance(self.daily_pnl, Decimal) else Decimal(str(self.daily_pnl))
        except (InvalidOperation, ValueError, TypeError):
            raise MarketDataValidationError("daily_pnl must be a finite Decimal") from None
        if not daily_pnl.is_finite():
            raise MarketDataValidationError("daily_pnl must be a finite Decimal")
        if peak < equity:
            raise MarketDataValidationError("peak_equity cannot be below current equity")
        if not isinstance(self.kill_switch_active, bool):
            raise MarketDataValidationError("kill_switch_active must be a boolean")
        if not isinstance(self.positions, Sequence) or isinstance(self.positions, (str, bytes)):
            raise MarketDataValidationError("positions must be an ordered sequence")
        positions = tuple(self.positions)
        if any(not isinstance(position, PaperPosition) for position in positions):
            raise MarketDataValidationError("every position must be a PaperPosition")
        ids = [position.instrument.instrument_id for position in positions]
        if len(ids) != len(set(ids)):
            raise MarketDataValidationError("portfolio contains duplicate instrument positions")
        if cash + sum((position.market_value for position in positions), Decimal("0")) != equity:
            raise MarketDataValidationError("cash plus position market values must equal portfolio equity")
        if not isinstance(self.seen_idempotency_keys, Sequence) or isinstance(self.seen_idempotency_keys, (str, bytes)):
            raise MarketDataValidationError("seen_idempotency_keys must be an ordered sequence")
        keys = tuple(self.seen_idempotency_keys)
        if any(not isinstance(key, str) or not key.strip() for key in keys):
            raise MarketDataValidationError("idempotency keys must be non-empty strings")
        object.__setattr__(self, "cash", cash)
        object.__setattr__(self, "equity", equity)
        object.__setattr__(self, "peak_equity", peak)
        object.__setattr__(self, "daily_pnl", daily_pnl)
        object.__setattr__(self, "positions", positions)
        object.__setattr__(self, "seen_idempotency_keys", keys)


@dataclass(frozen=True)
class PaperOrderIntent:
    idempotency_key: str
    instrument: Instrument
    side: str
    quantity: Decimal
    reference_price: Decimal
    provenance: MarketDataProvenance
    candle_complete: bool

    def __post_init__(self) -> None:
        if not isinstance(self.idempotency_key, str) or not self.idempotency_key.strip():
            raise MarketDataValidationError("idempotency_key must be non-empty")
        if not isinstance(self.instrument, Instrument):
            raise MarketDataValidationError("order instrument must be an Instrument")
        if self.side not in {"buy", "sell"}:
            raise MarketDataValidationError("side must be buy or sell")
        object.__setattr__(self, "quantity", _decimal(self.quantity, "order quantity"))
        object.__setattr__(self, "reference_price", _decimal(self.reference_price, "reference_price"))
        if not isinstance(self.provenance, MarketDataProvenance):
            raise MarketDataValidationError("provenance must be MarketDataProvenance")
        if self.provenance.venue != self.instrument.venue:
            raise MarketDataValidationError("market-data venue does not match order instrument")
        if not isinstance(self.candle_complete, bool):
            raise MarketDataValidationError("candle_complete must be a boolean")


@dataclass(frozen=True)
class PaperRiskDecision:
    approved: bool
    reasons: tuple[str, ...]
    order_notional: Decimal
    projected_gross_exposure: Decimal
    projected_position_exposure: Decimal
    projected_asset_class_exposure: Decimal
    evaluated_at: str
    reduce_only: bool


def evaluate_paper_order_risk(
    intent: PaperOrderIntent,
    portfolio: PaperPortfolioSnapshot,
    *,
    evaluated_at: datetime,
    config: PaperRiskConfig = PaperRiskConfig(),
) -> PaperRiskDecision:
    """Evaluate an internal paper-order intent; do not create or execute it."""
    if not isinstance(intent, PaperOrderIntent):
        raise MarketDataValidationError("intent must be a PaperOrderIntent")
    if not isinstance(portfolio, PaperPortfolioSnapshot):
        raise MarketDataValidationError("portfolio must be a PaperPortfolioSnapshot")
    if not isinstance(config, PaperRiskConfig):
        raise MarketDataValidationError("config must be a PaperRiskConfig")
    checked_at = _aware_utc(evaluated_at, "evaluated_at")
    observed_at = intent.provenance.observed_at
    age_seconds = (checked_at - observed_at).total_seconds()
    reasons: list[str] = []

    if intent.idempotency_key in portfolio.seen_idempotency_keys:
        reasons.append("duplicate_idempotency_key")
    if age_seconds < 0:
        reasons.append("market_data_from_future")
    elif age_seconds > config.max_market_data_age_seconds:
        reasons.append("stale_market_data")
    if intent.provenance.data_status not in {"delayed", "live"}:
        reasons.append("market_data_quality_not_eligible")
    if not intent.candle_complete:
        reasons.append("incomplete_market_candle")

    notional = intent.quantity * intent.reference_price
    gross = sum((position.market_value for position in portfolio.positions), Decimal("0"))
    current_position = next(
        (position for position in portfolio.positions
         if position.instrument.instrument_id == intent.instrument.instrument_id),
        None,
    )
    current_position_value = current_position.market_value if current_position else Decimal("0")
    current_class_value = sum(
        (position.market_value for position in portfolio.positions
         if position.instrument.asset_class == intent.instrument.asset_class),
        Decimal("0"),
    )
    projected_position = current_position_value
    projected_class = current_class_value
    projected_gross = gross
    reduce_only = intent.side == "sell"

    if intent.side == "buy":
        if portfolio.kill_switch_active:
            reasons.append("kill_switch_active")
        if portfolio.daily_pnl <= -(portfolio.equity * config.max_daily_loss_fraction):
            reasons.append("daily_loss_limit_reached")
        drawdown = (portfolio.peak_equity - portfolio.equity) / portfolio.peak_equity
        if drawdown >= config.max_drawdown_fraction:
            reasons.append("maximum_drawdown_reached")
        if notional > config.max_order_notional:
            reasons.append("maximum_order_notional_exceeded")
        if notional > portfolio.cash:
            reasons.append("insufficient_cash")
        projected_position = current_position_value + notional
        projected_class = current_class_value + notional
        projected_gross = gross + notional
        if projected_position > portfolio.equity * config.max_position_fraction:
            reasons.append("maximum_position_concentration_exceeded")
        if projected_class > portfolio.equity * config.max_asset_class_fraction:
            reasons.append("maximum_asset_class_exposure_exceeded")
        if projected_gross > portfolio.equity * config.max_portfolio_gross_fraction:
            reasons.append("maximum_portfolio_exposure_exceeded")
    else:
        if current_position is None or intent.quantity > current_position.quantity:
            reasons.append("sell_exceeds_existing_position")
        else:
            remaining_fraction = (current_position.quantity - intent.quantity) / current_position.quantity
            projected_position = current_position_value * remaining_fraction
            projected_class = current_class_value - current_position_value + projected_position
            projected_gross = gross - current_position_value + projected_position

    return PaperRiskDecision(
        approved=not reasons,
        reasons=tuple(reasons) if reasons else ("approved",),
        order_notional=notional,
        projected_gross_exposure=projected_gross,
        projected_position_exposure=projected_position,
        projected_asset_class_exposure=projected_class,
        evaluated_at=checked_at.isoformat(),
        reduce_only=reduce_only,
    )
