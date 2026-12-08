"""Deterministic multi-asset paper-trading orchestration.

Consumes caller-supplied validated OHLCV only. It connects the adaptive
strategy, internal risk evaluation and scoped SQLite paper ledger. No network,
broker, account or live-order capability exists in this module.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from .adaptive_strategy import AdaptiveStrategyConfig, evaluate_adaptive_strategy
from .market_data import Instrument, MarketDataValidationError, OHLCVBar, validate_series
from .paper_ledger import (
    DuplicatePaperEvent,
    PaperLedgerError,
    PaperLedgerSnapshot,
    PaperLedgerStore,
)
from .risk import (
    PaperOrderIntent,
    PaperPortfolioSnapshot,
    PaperPosition,
    PaperRiskConfig,
)


def _decimal(value: object, name: str, *, allow_zero: bool = False) -> Decimal:
    if isinstance(value, bool):
        raise MarketDataValidationError(f"{name} must be a finite Decimal")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise MarketDataValidationError(f"{name} must be a finite Decimal") from None
    if not result.is_finite() or (result < 0 if allow_zero else result <= 0):
        raise MarketDataValidationError(f"{name} must be finite and {'non-negative' if allow_zero else 'positive'}")
    return result


@dataclass(frozen=True)
class PaperTradingConfig:
    strategy_config: AdaptiveStrategyConfig = field(default_factory=AdaptiveStrategyConfig)
    risk_config: PaperRiskConfig = field(default_factory=PaperRiskConfig)
    allocation_fraction: Decimal = Decimal("0.10")
    fee_bps: Decimal = Decimal("5")
    spread_bps: Decimal = Decimal("2")
    slippage_bps: Decimal = Decimal("3")
    kill_switch_active: bool = False
    strategy_version: str = "adaptive-v1"

    def __post_init__(self) -> None:
        if not isinstance(self.strategy_config, AdaptiveStrategyConfig):
            raise MarketDataValidationError("strategy_config must be AdaptiveStrategyConfig")
        if not isinstance(self.risk_config, PaperRiskConfig):
            raise MarketDataValidationError("risk_config must be PaperRiskConfig")
        allocation = _decimal(self.allocation_fraction, "allocation_fraction")
        if allocation > 1:
            raise MarketDataValidationError("allocation_fraction must not exceed 1")
        fee = _decimal(self.fee_bps, "fee_bps", allow_zero=True)
        spread = _decimal(self.spread_bps, "spread_bps", allow_zero=True)
        slippage = _decimal(self.slippage_bps, "slippage_bps", allow_zero=True)
        adverse_rate = spread / Decimal("20000") + slippage / Decimal("10000")
        if adverse_rate >= 1:
            raise MarketDataValidationError("spread and slippage assumptions must be below 100%")
        if not isinstance(self.kill_switch_active, bool):
            raise MarketDataValidationError("kill_switch_active must be boolean")
        if not isinstance(self.strategy_version, str) or not self.strategy_version.strip():
            raise MarketDataValidationError("strategy_version must be non-empty")
        object.__setattr__(self, "allocation_fraction", allocation)
        object.__setattr__(self, "fee_bps", fee)
        object.__setattr__(self, "spread_bps", spread)
        object.__setattr__(self, "slippage_bps", slippage)


@dataclass(frozen=True)
class PaperTradingAction:
    instrument_id: str
    regime: str
    policy: str
    side: str
    signal_at: str
    execution_at: str
    approved: bool
    reasons: tuple[str, ...]
    filled: bool
    fill_id: str | None


@dataclass(frozen=True)
class PaperTradingRunSummary:
    actions: tuple[PaperTradingAction, ...]
    accepted_orders: int
    rejected_orders: int
    fills: int
    duplicate_signals_skipped: int
    final_snapshot: PaperLedgerSnapshot
    simulated_only: bool = True
    live_execution_enabled: bool = False


class PaperTradingService:
    """Run adaptive signals through risk and a scoped paper ledger."""

    def __init__(
        self,
        store: PaperLedgerStore,
        *,
        config: PaperTradingConfig = PaperTradingConfig(),
    ) -> None:
        if not isinstance(store, PaperLedgerStore):
            raise PaperLedgerError("a scoped PaperLedgerStore is required")
        if not isinstance(config, PaperTradingConfig):
            raise PaperLedgerError("config must be PaperTradingConfig")
        self._store = store
        self._config = config

    def run(
        self,
        market_data: Mapping[str, Sequence[OHLCVBar]],
        *,
        instruments: Mapping[str, Instrument],
    ) -> PaperTradingRunSummary:
        if not isinstance(market_data, Mapping) or not isinstance(instruments, Mapping):
            raise MarketDataValidationError("market_data and instruments must be mappings")

        prepared: dict[str, tuple[OHLCVBar, ...]] = {}
        for instrument_id, raw_bars in market_data.items():
            instrument = instruments.get(instrument_id)
            if not isinstance(instrument, Instrument):
                raise MarketDataValidationError(f"missing canonical instrument metadata for {instrument_id}")
            validated = validate_series(raw_bars)
            if validated[0].instrument_id != instrument.instrument_id:
                raise MarketDataValidationError("market-data series does not match its instrument key")
            if any(bar.provenance.venue != instrument.venue for bar in validated):
                raise MarketDataValidationError("market-data venue does not match its instrument")
            completed = tuple(bar for bar in validated if bar.complete)
            if completed:
                prepared[instrument_id] = completed

        if not prepared:
            return PaperTradingRunSummary((), 0, 0, 0, 0, self._store.replay())

        minimum_history = max(
            self._config.strategy_config.slow_window,
            self._config.strategy_config.momentum_window + 1,
        )
        candidates: list[tuple[object, str, OHLCVBar, OHLCVBar, object]] = []
        for instrument_id, bars in prepared.items():
            instrument = instruments[instrument_id]
            for signal_index in range(minimum_history - 1, len(bars) - 1):
                signal_bar = bars[signal_index]
                next_bar = bars[signal_index + 1]
                signal = evaluate_adaptive_strategy(
                    bars[: signal_index + 1],
                    self._config.strategy_config,
                    instrument=instrument,
                )
                candidates.append((
                    next_bar.start_at,
                    instrument_id,
                    signal_bar,
                    next_bar,
                    signal,
                ))
        candidates.sort(key=lambda item: (item[0], item[1]))

        initial_snapshot = self._store.replay()
        session_start_equity = initial_snapshot.equity
        peak_equity = initial_snapshot.equity
        current_session_day = None
        actions: list[PaperTradingAction] = []
        duplicates_skipped = 0
        fee_rate = self._config.fee_bps / Decimal("10000")
        adverse_rate = (
            self._config.spread_bps / Decimal("20000")
            + self._config.slippage_bps / Decimal("10000")
        )
        exit_regimes = {"trending_down", "range_bound", "high_volatility", "transition"}

        for event_time, instrument_id, signal_bar, next_bar, signal in candidates:
            instrument = instruments[instrument_id]
            if self._store.has_signal_checkpoint(
                instrument,
                strategy_version=self._config.strategy_version,
                signal_at=signal_bar.end_at,
            ):
                duplicates_skipped += 1
                continue

            # Mark all open positions using the latest available bar at this
            # event time. Missing or synthetic marks fail closed.
            current = self._store.replay()
            for held in current.positions:
                held_instrument = instruments.get(held.instrument_id)
                held_bars = prepared.get(held.instrument_id)
                if held_instrument is None or not held_bars:
                    raise PaperLedgerError("open paper position has no supplied market-data series")
                available = [bar for bar in held_bars if bar.start_at <= event_time]
                if not available:
                    raise PaperLedgerError("no current market mark is available for an open paper position")
                mark_bar = available[-1]
                mark_price = mark_bar.close if mark_bar.end_at <= event_time else mark_bar.open
                try:
                    self._store.record_mark(
                        held_instrument,
                        price=mark_price,
                        provenance=mark_bar.provenance,
                        occurred_at=event_time,
                    )
                except DuplicatePaperEvent:
                    pass

            current = self._store.replay()
            session_day = event_time.date()
            if current_session_day != session_day:
                current_session_day = session_day
                session_start_equity = current.equity
            peak_equity = max(peak_equity, current.equity)
            risk_positions = tuple(
                PaperPosition(
                    instruments[position.instrument_id],
                    position.quantity,
                    position.market_value,
                )
                for position in current.positions
                if position.instrument_id in instruments
            )
            if len(risk_positions) != len(current.positions):
                raise PaperLedgerError("instrument registry is incomplete for the current paper portfolio")
            portfolio = PaperPortfolioSnapshot(
                cash=current.cash,
                equity=current.equity,
                peak_equity=peak_equity,
                daily_pnl=current.equity - session_start_equity,
                positions=risk_positions,
                kill_switch_active=self._config.kill_switch_active,
            )
            existing = next(
                (position for position in current.positions if position.instrument_id == instrument_id),
                None,
            )
            side = None
            if signal.regime == "trending_up" and existing is None:
                side = "buy"
            elif existing is not None and signal.regime in exit_regimes:
                side = "sell"

            if side is None:
                try:
                    self._store.record_signal_checkpoint(
                        instrument,
                        strategy_version=self._config.strategy_version,
                        signal_at=signal_bar.end_at,
                        occurred_at=event_time,
                    )
                except DuplicatePaperEvent:
                    duplicates_skipped += 1
                continue

            reference_price = next_bar.open
            fill_price = reference_price * (
                Decimal("1") + adverse_rate if side == "buy" else Decimal("1") - adverse_rate
            )
            if side == "buy":
                budget = current.cash * self._config.allocation_fraction / (Decimal("1") + fee_rate)
                quantity = budget / fill_price if budget > 0 else Decimal("0")
            else:
                quantity = existing.quantity
            if quantity <= 0:
                self._store.record_signal_checkpoint(
                    instrument,
                    strategy_version=self._config.strategy_version,
                    signal_at=signal_bar.end_at,
                    occurred_at=event_time,
                )
                continue

            order_key = (
                f"{self._config.strategy_version}:{instrument_id}:"
                f"{signal_bar.end_at.isoformat()}:{side}"
            )
            intent = PaperOrderIntent(
                idempotency_key=order_key,
                instrument=instrument,
                side=side,
                quantity=quantity,
                reference_price=reference_price,
                provenance=next_bar.provenance,
                candle_complete=True,
            )
            fill_id = order_key + ":fill"
            fill_fee = quantity * fill_price * fee_rate
            try:
                decision = self._store.record_risk_decision(
                    intent,
                    portfolio,
                    evaluated_at=next_bar.provenance.observed_at,
                    occurred_at=event_time,
                    config=self._config.risk_config,
                )
            except DuplicatePaperEvent:
                # Recover an accepted-but-not-yet-filled event after an
                # interrupted run. Repeated fills are idempotently rejected.
                recovered = False
                try:
                    self._store.record_fill(
                        intent,
                        fill_id=fill_id,
                        quantity=quantity,
                        price=fill_price,
                        fee=fill_fee,
                        occurred_at=event_time,
                    )
                    recovered = True
                except (DuplicatePaperEvent, PaperLedgerError):
                    pass
                try:
                    self._store.record_signal_checkpoint(
                        instrument,
                        strategy_version=self._config.strategy_version,
                        signal_at=signal_bar.end_at,
                        occurred_at=event_time,
                    )
                except DuplicatePaperEvent:
                    pass
                duplicates_skipped += 1
                if recovered:
                    actions.append(PaperTradingAction(
                        instrument_id, signal.regime, signal.policy, side,
                        signal_bar.end_at.isoformat(), event_time.isoformat(),
                        True, ("recovered_existing_accepted_order",), True, fill_id,
                    ))
                continue

            filled = False
            if decision.approved:
                self._store.record_fill(
                    intent,
                    fill_id=fill_id,
                    quantity=quantity,
                    price=fill_price,
                    fee=fill_fee,
                    occurred_at=event_time,
                )
                filled = True
            self._store.record_signal_checkpoint(
                instrument,
                strategy_version=self._config.strategy_version,
                signal_at=signal_bar.end_at,
                occurred_at=event_time,
            )
            actions.append(PaperTradingAction(
                instrument_id,
                signal.regime,
                signal.policy,
                side,
                signal_bar.end_at.isoformat(),
                event_time.isoformat(),
                decision.approved,
                decision.reasons,
                filled,
                fill_id if filled else None,
            ))

        # Persist a final mark for every open position using the last completed
        # close supplied for that instrument.
        final_snapshot = self._store.replay()
        for position in final_snapshot.positions:
            instrument = instruments.get(position.instrument_id)
            bars = prepared.get(position.instrument_id)
            if instrument is None or not bars:
                raise PaperLedgerError("cannot final-mark an unpriced paper position")
            last_bar = bars[-1]
            try:
                self._store.record_mark(
                    instrument,
                    price=last_bar.close,
                    provenance=last_bar.provenance,
                    occurred_at=last_bar.end_at,
                )
            except DuplicatePaperEvent:
                pass

        final_snapshot = self._store.replay()
        return PaperTradingRunSummary(
            actions=tuple(actions),
            accepted_orders=sum(1 for action in actions if action.approved),
            rejected_orders=sum(1 for action in actions if not action.approved and "duplicate_order_skipped" not in action.reasons),
            fills=sum(1 for action in actions if action.filled),
            duplicate_signals_skipped=duplicates_skipped,
            final_snapshot=final_snapshot,
        )
