"""Deterministic spot-only paper backtester. Never sends or simulates exchange orders."""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

from .research import Candle, SignalAction, StrategyConfig, StrategySignal, assess_long_risk, generate_signal


@dataclass(frozen=True)
class PaperTrade:
    entry_timestamp: int
    exit_timestamp: int
    quantity: float
    entry_price: float
    exit_price: float
    gross_pnl: float
    fees_paid: float
    net_pnl: float
    exit_reason: str


@dataclass(frozen=True)
class BacktestResult:
    initial_cash: float
    final_equity: float
    total_return_fraction: float
    max_drawdown_fraction: float
    trade_count: int
    winning_trades: int
    losing_trades: int
    win_rate_fraction: float
    gross_pnl: float
    fees_paid: float
    net_pnl: float
    trades: tuple[PaperTrade, ...]
    equity_curve: tuple[tuple[int, float], ...]
    execution_enabled: bool = False


@dataclass
class _OpenPosition:
    entry_timestamp: int
    quantity: float
    entry_price: float
    entry_fee: float
    stop_price: float
    target_price: float


def _atr(candles: Sequence[Candle], period: int) -> float | None:
    if len(candles) < period:
        return None
    ranges = []
    for index, candle in enumerate(candles):
        if index == 0:
            ranges.append(candle.high - candle.low)
        else:
            previous_close = candles[index - 1].close
            ranges.append(max(candle.high - candle.low, abs(candle.high - previous_close), abs(candle.low - previous_close)))
    value = sum(ranges[-period:]) / period
    return value if math.isfinite(value) and value > 0 else None


def run_spot_paper_backtest(
    candles: Sequence[Candle],
    *,
    initial_cash: float,
    config: StrategyConfig = StrategyConfig(),
    expected_interval_seconds: int | None = None,
) -> BacktestResult:
    """Replay closed-candle signals with next-open fills and conservative costs.

    Signals are computed only from candles available before each simulated
    opening. Stop/target collisions assume the stop is hit first. Positions
    are spot-long only, unleveraged, and force-closed at the final close.
    """
    if not isinstance(candles, (list, tuple)) or any(not isinstance(candle, Candle) for candle in candles):
        raise ValueError("candles must be a list or tuple of validated Candle values.")
    if isinstance(initial_cash, bool) or not isinstance(initial_cash, (int, float)) or not math.isfinite(initial_cash) or initial_cash <= 0:
        raise ValueError("initial_cash must be positive and finite.")
    if len(candles) < 2:
        raise ValueError("At least two candles are required for next-open simulation.")
    if any(candles[i].timestamp >= candles[i + 1].timestamp for i in range(len(candles) - 1)):
        raise ValueError("candle timestamps must be strictly increasing.")
    if expected_interval_seconds is not None:
        if isinstance(expected_interval_seconds, bool) or not isinstance(expected_interval_seconds, int) or expected_interval_seconds <= 0:
            raise ValueError("expected_interval_seconds must be a positive integer.")
        if any(candles[i + 1].timestamp - candles[i].timestamp != expected_interval_seconds for i in range(len(candles) - 1)):
            raise ValueError("Candle series contains missing or irregular intervals.")

    cash = float(initial_cash)
    position: _OpenPosition | None = None
    last_exit_timestamp: int | None = None
    trades: list[PaperTrade] = []
    curve: list[tuple[int, float]] = [(candles[0].timestamp, cash)]
    peak_equity = cash
    max_drawdown = 0.0
    fee_rate = config.taker_fee_bps / 10_000.0
    slippage_rate = config.slippage_bps / 10_000.0

    def close_position(timestamp: int, raw_exit: float, reason: str) -> None:
        nonlocal cash, position, last_exit_timestamp
        assert position is not None
        exit_price = raw_exit * (1.0 - slippage_rate)
        exit_fee = position.quantity * exit_price * fee_rate
        cash += position.quantity * exit_price - exit_fee
        gross = (exit_price - position.entry_price) * position.quantity
        fees = position.entry_fee + exit_fee
        trades.append(PaperTrade(
            entry_timestamp=position.entry_timestamp,
            exit_timestamp=timestamp,
            quantity=position.quantity,
            entry_price=position.entry_price,
            exit_price=exit_price,
            gross_pnl=gross,
            fees_paid=fees,
            net_pnl=gross - fees,
            exit_reason=reason,
        ))
        position = None
        last_exit_timestamp = timestamp

    for index in range(1, len(candles)):
        candle = candles[index]
        # Signal is calculated using only completed data strictly before
        # this candle opens. The simulated fill is at this candle's open.
        signal: StrategySignal = generate_signal(
            candles[:index], account_equity=max(cash, 1e-9), config=config
        )

        if position is not None:
            if candle.open <= position.stop_price:
                close_position(candle.timestamp, candle.open, "stop_gap")
            elif candle.open >= position.target_price:
                close_position(candle.timestamp, candle.open, "target_gap")
            elif signal.action is SignalAction.EXIT:
                close_position(candle.timestamp, candle.open, "strategy_exit")
            else:
                stop_hit = candle.low <= position.stop_price
                target_hit = candle.high >= position.target_price
                if stop_hit:
                    # OHLC candles do not reveal intrabar order. Assume the
                    # adverse stop is hit first if both levels are crossed.
                    close_position(candle.timestamp, position.stop_price, "stop")
                elif target_hit:
                    close_position(candle.timestamp, position.target_price, "target")

        if position is None and last_exit_timestamp != candle.timestamp and signal.action is SignalAction.BUY:
            atr = _atr(candles[:index], config.atr_period)
            if atr is not None:
                entry_price = candle.open * (1.0 + slippage_rate)
                risk = assess_long_risk(
                    entry_price=entry_price,
                    atr=atr,
                    account_equity=cash,
                    config=config,
                )
                if risk.accepted:
                    quantity = risk.quantity
                    entry_fee = quantity * entry_price * fee_rate
                    required_cash = quantity * entry_price + entry_fee
                    if required_cash <= cash:
                        cash -= required_cash
                        distance = atr * config.stop_atr_multiple
                        position = _OpenPosition(
                            entry_timestamp=candle.timestamp,
                            quantity=quantity,
                            entry_price=entry_price,
                            entry_fee=entry_fee,
                            stop_price=entry_price - distance,
                            target_price=entry_price + distance * config.reward_multiple,
                        )
                        # Include the entry candle's post-open range. If both
                        # stop and target are touched, resolve conservatively.
                        stop_hit = candle.low <= position.stop_price
                        target_hit = candle.high >= position.target_price
                        if stop_hit:
                            close_position(candle.timestamp, position.stop_price, "stop")
                        elif target_hit:
                            close_position(candle.timestamp, position.target_price, "target")

        equity = cash + (position.quantity * candle.close if position else 0.0)
        curve.append((candle.timestamp, equity))
        peak_equity = max(peak_equity, equity)
        if peak_equity > 0:
            max_drawdown = max(max_drawdown, (peak_equity - equity) / peak_equity)

    if position is not None:
        close_position(candles[-1].timestamp, candles[-1].close, "end_of_test")
        curve[-1] = (candles[-1].timestamp, cash)

    gross_pnl = sum(trade.gross_pnl for trade in trades)
    fees_paid = sum(trade.fees_paid for trade in trades)
    net_pnl = sum(trade.net_pnl for trade in trades)
    wins = sum(trade.net_pnl > 0 for trade in trades)
    losses = sum(trade.net_pnl < 0 for trade in trades)
    count = len(trades)
    return BacktestResult(
        initial_cash=float(initial_cash),
        final_equity=cash,
        total_return_fraction=(cash - initial_cash) / initial_cash,
        max_drawdown_fraction=max_drawdown,
        trade_count=count,
        winning_trades=wins,
        losing_trades=losses,
        win_rate_fraction=(wins / count if count else 0.0),
        gross_pnl=gross_pnl,
        fees_paid=fees_paid,
        net_pnl=net_pnl,
        trades=tuple(trades),
        equity_curve=tuple(curve),
        execution_enabled=False,
    )
