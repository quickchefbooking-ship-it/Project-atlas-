"""Deterministic historical paper backtest for the adaptive research policy.

Signals are calculated only from completed bars available at that point and
fills are simulated at the following bar's open. No provider, broker, account,
persistence, or live-order integration is present.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from .adaptive_strategy import AdaptiveStrategyConfig, evaluate_adaptive_strategy
from .market_data import Instrument, MarketDataValidationError, OHLCVBar, validate_series


def _decimal_setting(value: object, name: str, *, allow_zero: bool) -> Decimal:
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


@dataclass(frozen=True)
class AdaptiveBacktestConfig:
    """Explicit paper-simulation capital allocation and execution costs."""

    initial_cash: Decimal = Decimal("10000")
    allocation_fraction: Decimal = Decimal("0.10")
    fee_bps: Decimal = Decimal("5")
    spread_bps: Decimal = Decimal("2")
    slippage_bps: Decimal = Decimal("3")

    def __post_init__(self) -> None:
        initial_cash = _decimal_setting(self.initial_cash, "initial_cash", allow_zero=False)
        allocation = _decimal_setting(self.allocation_fraction, "allocation_fraction", allow_zero=False)
        if allocation > 1:
            raise MarketDataValidationError("allocation_fraction must not exceed 1")
        fee = _decimal_setting(self.fee_bps, "fee_bps", allow_zero=True)
        spread = _decimal_setting(self.spread_bps, "spread_bps", allow_zero=True)
        slippage = _decimal_setting(self.slippage_bps, "slippage_bps", allow_zero=True)
        adverse_price_move = spread / Decimal("20000") + slippage / Decimal("10000")
        if adverse_price_move >= 1:
            raise MarketDataValidationError("spread and slippage assumptions must be below 100%")
        object.__setattr__(self, "initial_cash", initial_cash)
        object.__setattr__(self, "allocation_fraction", allocation)
        object.__setattr__(self, "fee_bps", fee)
        object.__setattr__(self, "spread_bps", spread)
        object.__setattr__(self, "slippage_bps", slippage)


@dataclass(frozen=True)
class PaperBacktestTrade:
    entry_at: str
    exit_at: str
    quantity: Decimal
    entry_price: Decimal
    exit_price: Decimal
    entry_fee: Decimal
    exit_fee: Decimal
    net_pnl: Decimal


@dataclass(frozen=True)
class PaperEquityPoint:
    at: str
    cash: Decimal
    position_value: Decimal
    equity: Decimal


@dataclass(frozen=True)
class AdaptiveBacktestResult:
    instrument_id: str
    asset_class: str
    interval: str
    source_id: str
    source_version: str
    data_status: str
    bars_used: int
    start_at: str | None
    end_at: str | None
    initial_cash: Decimal
    final_equity: Decimal
    total_return: Decimal
    max_drawdown: Decimal
    fees_paid: Decimal
    closed_trade_count: int
    trades: tuple[PaperBacktestTrade, ...]
    equity_curve: tuple[PaperEquityPoint, ...]
    open_position_quantity: Decimal
    open_position_entry_at: str | None
    open_position_entry_price: Decimal | None
    unrealized_pnl: Decimal
    simulated_only: bool = True
    live_execution_enabled: bool = False


def run_adaptive_backtest(
    bars: Sequence[OHLCVBar],
    *,
    instrument: Instrument,
    strategy_config: AdaptiveStrategyConfig = AdaptiveStrategyConfig(),
    backtest_config: AdaptiveBacktestConfig = AdaptiveBacktestConfig(),
) -> AdaptiveBacktestResult:
    """Run a long-only adaptive paper backtest with next-bar-open fills.

    At each completed candle close, the strategy sees only the prefix ending at
    that candle. A simulated entry/exit occurs no earlier than the next candle's
    open. Costs are applied adversely: half-spread plus slippage on each fill,
    and commission on both entry and exit. No shorting or leverage is used.
    """
    if not isinstance(instrument, Instrument):
        raise MarketDataValidationError("instrument must be an Instrument")
    if not isinstance(strategy_config, AdaptiveStrategyConfig):
        raise MarketDataValidationError("strategy_config must be an AdaptiveStrategyConfig")
    if not isinstance(backtest_config, AdaptiveBacktestConfig):
        raise MarketDataValidationError("backtest_config must be an AdaptiveBacktestConfig")
    if not isinstance(bars, Sequence) or isinstance(bars, (str, bytes)):
        raise MarketDataValidationError("bars must be an ordered OHLCV sequence")

    validated = validate_series(bars) if bars else ()
    if validated:
        if validated[0].instrument_id != instrument.instrument_id:
            raise MarketDataValidationError("instrument metadata does not match the OHLCV series")
        if any(bar.provenance.venue != instrument.venue for bar in validated):
            raise MarketDataValidationError("instrument venue does not match OHLCV provenance")
    completed = tuple(bar for bar in validated if bar.complete)
    provenance = (completed or validated)[0].provenance if validated else None
    interval = validated[0].interval if validated else ""
    source_id = provenance.source_id if provenance else "unavailable"
    source_version = provenance.source_version if provenance else "unavailable"
    data_status = provenance.data_status if provenance else "unavailable"

    cash = backtest_config.initial_cash
    quantity = Decimal("0")
    entry_price = Decimal("0")
    entry_fee = Decimal("0")
    entry_at = ""
    fees_paid = Decimal("0")
    trades: list[PaperBacktestTrade] = []
    equity_curve: list[PaperEquityPoint] = []
    fee_rate = backtest_config.fee_bps / Decimal("10000")
    adverse_rate = (
        backtest_config.spread_bps / Decimal("20000")
        + backtest_config.slippage_bps / Decimal("10000")
    )
    minimum_history = max(strategy_config.slow_window, strategy_config.momentum_window + 1)

    def record_equity(bar: OHLCVBar) -> None:
        position_value = quantity * bar.close
        equity_curve.append(PaperEquityPoint(
            at=bar.end_at.isoformat(),
            cash=cash,
            position_value=position_value,
            equity=cash + position_value,
        ))

    for signal_index in range(minimum_history - 1, len(completed) - 1):
        signal_bars = completed[: signal_index + 1]
        signal = evaluate_adaptive_strategy(
            signal_bars,
            strategy_config,
            instrument=instrument,
        )
        next_bar = completed[signal_index + 1]

        if quantity == 0 and signal.regime == "trending_up":
            fill_price = next_bar.open * (Decimal("1") + adverse_rate)
            available_notional = cash * backtest_config.allocation_fraction
            notional = available_notional / (Decimal("1") + fee_rate)
            if notional > 0:
                quantity = notional / fill_price
                entry_fee = notional * fee_rate
                cash -= notional + entry_fee
                fees_paid += entry_fee
                entry_price = fill_price
                entry_at = next_bar.start_at.isoformat()

        elif quantity > 0 and signal.regime in {
            "trending_down", "range_bound", "high_volatility", "transition"
        }:
            fill_price = next_bar.open * (Decimal("1") - adverse_rate)
            gross_proceeds = quantity * fill_price
            exit_fee = gross_proceeds * fee_rate
            cash += gross_proceeds - exit_fee
            fees_paid += exit_fee
            trades.append(PaperBacktestTrade(
                entry_at=entry_at,
                exit_at=next_bar.start_at.isoformat(),
                quantity=quantity,
                entry_price=entry_price,
                exit_price=fill_price,
                entry_fee=entry_fee,
                exit_fee=exit_fee,
                net_pnl=(fill_price - entry_price) * quantity - entry_fee - exit_fee,
            ))
            quantity = Decimal("0")
            entry_price = Decimal("0")
            entry_fee = Decimal("0")
            entry_at = ""

        record_equity(next_bar)

    if completed and (not equity_curve or equity_curve[-1].at != completed[-1].end_at.isoformat()):
        record_equity(completed[-1])

    final_bar = completed[-1] if completed else None
    position_value = quantity * final_bar.close if final_bar else Decimal("0")
    final_equity = cash + position_value
    peak = backtest_config.initial_cash
    max_drawdown = Decimal("0")
    for point in equity_curve:
        peak = max(peak, point.equity)
        if peak > 0:
            drawdown = (peak - point.equity) / peak
            max_drawdown = max(max_drawdown, drawdown)
    total_return = (
        (final_equity - backtest_config.initial_cash) / backtest_config.initial_cash
    )

    unrealized_pnl = (
        (final_bar.close - entry_price) * quantity - entry_fee
        if final_bar and quantity > 0 else Decimal("0")
    )
    return AdaptiveBacktestResult(
        instrument_id=instrument.instrument_id,
        asset_class=instrument.asset_class,
        interval=interval,
        source_id=source_id,
        source_version=source_version,
        data_status=data_status,
        bars_used=len(completed),
        start_at=completed[0].start_at.isoformat() if completed else None,
        end_at=final_bar.end_at.isoformat() if final_bar else None,
        initial_cash=backtest_config.initial_cash,
        final_equity=final_equity,
        total_return=total_return,
        max_drawdown=max_drawdown,
        fees_paid=fees_paid,
        closed_trade_count=len(trades),
        trades=tuple(trades),
        equity_curve=tuple(equity_curve),
        open_position_quantity=quantity,
        open_position_entry_at=entry_at or None,
        open_position_entry_price=entry_price if quantity > 0 else None,
        unrealized_pnl=unrealized_pnl,
    )
