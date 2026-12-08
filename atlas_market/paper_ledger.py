"""Append-only SQLite event store for isolated paper-trading ledgers.

Schema creation is explicit, not an application-startup side effect. Every
operation obtains tenant/owner/account scope from an injected trusted provider.
This module has no HTTP route, broker connection, or live order capability.
"""
from __future__ import annotations

from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import sqlite3
import uuid
from typing import Iterator

from .market_data import Instrument
from .risk import (
    PaperOrderIntent,
    PaperPortfolioSnapshot,
    PaperRiskConfig,
    PaperRiskDecision,
    evaluate_paper_order_risk,
)


_TABLE = "atlas_paper_ledger_events"


class PaperLedgerError(ValueError):
    """Raised when a paper-ledger operation violates its event contract."""


class DuplicatePaperEvent(PaperLedgerError):
    """Raised when an idempotency key has already been recorded."""


def _decimal(value: object, name: str, *, allow_zero: bool = False) -> Decimal:
    if isinstance(value, bool):
        raise PaperLedgerError(f"{name} must be a finite Decimal")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise PaperLedgerError(f"{name} must be a finite Decimal") from None
    if not result.is_finite() or (result < 0 if allow_zero else result <= 0):
        raise PaperLedgerError(f"{name} must be finite and {'non-negative' if allow_zero else 'positive'}")
    return result


def _timestamp(value: datetime) -> str:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise PaperLedgerError("occurred_at must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat()


@contextmanager
def _atomic(db: sqlite3.Connection) -> Iterator[None]:
    if db.in_transaction:
        savepoint = "paper_ledger_" + uuid.uuid4().hex
        db.execute(f"SAVEPOINT {savepoint}")
        try:
            yield
        except BaseException:
            try:
                db.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
            finally:
                db.execute(f"RELEASE SAVEPOINT {savepoint}")
            raise
        else:
            db.execute(f"RELEASE SAVEPOINT {savepoint}")
        return
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        db.rollback()
        raise
    else:
        try:
            db.commit()
        except BaseException:
            db.rollback()
            raise


@dataclass(frozen=True)
class PaperLedgerScope:
    tenant_id: str
    owner_key: str
    account_id: str

    def __post_init__(self) -> None:
        for name in ("tenant_id", "owner_key", "account_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise PaperLedgerError(f"{name} must be non-empty")


@dataclass(frozen=True)
class PaperLedgerPosition:
    instrument_id: str
    asset_class: str
    quantity: Decimal
    average_cost: Decimal
    last_fill_price: Decimal
    market_value: Decimal


@dataclass(frozen=True)
class PaperLedgerSnapshot:
    tenant_id: str
    owner_key: str
    account_id: str
    cash: Decimal
    equity: Decimal
    fees_paid: Decimal
    realised_pnl: Decimal
    positions: tuple[PaperLedgerPosition, ...]
    event_count: int
    last_sequence: int
    accepted_orders: int
    rejected_orders: int
    fills: int
    simulated_only: bool = True
    live_execution_enabled: bool = False


class PaperLedgerStore:
    """Scoped append-only event store; caller supplies DB and trusted scope resolver."""

    def __init__(
        self,
        db: sqlite3.Connection,
        *,
        scope_provider: Callable[[], PaperLedgerScope],
    ) -> None:
        if not isinstance(db, sqlite3.Connection):
            raise PaperLedgerError("a caller-managed SQLite connection is required")
        if not callable(scope_provider):
            raise PaperLedgerError("a trusted scope_provider is required")
        self._db = db
        self._scope_provider = scope_provider

    @staticmethod
    def initialize_schema(db: sqlite3.Connection) -> None:
        """Explicitly initialize an isolated paper-ledger database/schema."""
        if not isinstance(db, sqlite3.Connection):
            raise PaperLedgerError("a SQLite connection is required")
        with _atomic(db):
            db.execute(f"""
            CREATE TABLE IF NOT EXISTS {_TABLE} (
                tenant_id TEXT NOT NULL,
                owner_key TEXT NOT NULL,
                account_id TEXT NOT NULL,
                sequence INTEGER NOT NULL,
                event_key TEXT NOT NULL,
                event_type TEXT NOT NULL CHECK (
                    event_type IN ('opening_balance','order_accepted','order_rejected','fill','mark','signal_checkpoint')
                ),
                order_key TEXT,
                instrument_id TEXT,
                asset_class TEXT,
                side TEXT,
                quantity TEXT,
                price TEXT,
                fee TEXT,
                occurred_at TEXT NOT NULL,
                source_id TEXT,
                source_version TEXT,
                data_status TEXT,
                metadata_json TEXT NOT NULL,
                PRIMARY KEY (tenant_id, owner_key, account_id, sequence),
                UNIQUE (tenant_id, owner_key, account_id, event_key)
            )
            """)
            db.execute(f"""
                CREATE TRIGGER IF NOT EXISTS atlas_paper_ledger_no_update
                BEFORE UPDATE ON {_TABLE}
                BEGIN
                    SELECT RAISE(ABORT, 'paper ledger is append-only');
                END
            """)
            db.execute(f"""
                CREATE TRIGGER IF NOT EXISTS atlas_paper_ledger_no_delete
                BEFORE DELETE ON {_TABLE}
                BEGIN
                    SELECT RAISE(ABORT, 'paper ledger is append-only');
                END
            """)

    def _scope(self) -> PaperLedgerScope:
        scope = self._scope_provider()
        if not isinstance(scope, PaperLedgerScope):
            raise PaperLedgerError("scope provider did not return a PaperLedgerScope")
        return scope

    def _next_sequence(self, scope: PaperLedgerScope) -> int:
        row = self._db.execute(
            f"SELECT COALESCE(MAX(sequence), 0) FROM {_TABLE} "
            "WHERE tenant_id=? AND owner_key=? AND account_id=?",
            (scope.tenant_id, scope.owner_key, scope.account_id),
        ).fetchone()
        return int(row[0]) + 1

    def _insert_event(
        self,
        scope: PaperLedgerScope,
        *,
        event_key: str,
        event_type: str,
        occurred_at: str,
        order_key: str | None = None,
        instrument_id: str | None = None,
        asset_class: str | None = None,
        side: str | None = None,
        quantity: Decimal | None = None,
        price: Decimal | None = None,
        fee: Decimal | None = None,
        source_id: str | None = None,
        source_version: str | None = None,
        data_status: str | None = None,
        metadata: dict[str, object] | None = None,
    ) -> int:
        sequence = self._next_sequence(scope)
        try:
            self._db.execute(
                f"""INSERT INTO {_TABLE} (
                    tenant_id, owner_key, account_id, sequence, event_key,
                    event_type, order_key, instrument_id, asset_class, side,
                    quantity, price, fee, occurred_at, source_id, source_version,
                    data_status, metadata_json
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    scope.tenant_id, scope.owner_key, scope.account_id, sequence,
                    event_key, event_type, order_key, instrument_id, asset_class,
                    side, str(quantity) if quantity is not None else None,
                    str(price) if price is not None else None,
                    str(fee) if fee is not None else None, occurred_at,
                    source_id, source_version, data_status,
                    json.dumps(metadata or {}, sort_keys=True, separators=(",", ":"), allow_nan=False),
                ),
            )
        except sqlite3.IntegrityError as exc:
            if "event_key" in str(exc) or "UNIQUE constraint failed" in str(exc):
                raise DuplicatePaperEvent("paper ledger event key already exists") from None
            raise
        return sequence

    def open_ledger(
        self,
        initial_cash: Decimal,
        *,
        occurred_at: datetime,
        opening_key: str = "opening-balance",
    ) -> int:
        cash = _decimal(initial_cash, "initial_cash")
        if not isinstance(opening_key, str) or not opening_key.strip():
            raise PaperLedgerError("opening_key must be non-empty")
        scope = self._scope()
        with _atomic(self._db):
            existing = self._db.execute(
                f"SELECT 1 FROM {_TABLE} WHERE tenant_id=? AND owner_key=? AND account_id=? "
                "AND event_type='opening_balance' LIMIT 1",
                (scope.tenant_id, scope.owner_key, scope.account_id),
            ).fetchone()
            if existing:
                raise DuplicatePaperEvent("paper ledger is already open")
            return self._insert_event(
                scope,
                event_key="opening:" + opening_key,
                event_type="opening_balance",
                occurred_at=_timestamp(occurred_at),
                price=cash,
                metadata={"currency": "account-base-currency", "simulated_only": True},
            )

    def record_risk_decision(
        self,
        intent: PaperOrderIntent,
        portfolio: PaperPortfolioSnapshot,
        *,
        evaluated_at: datetime,
        occurred_at: datetime,
        config: PaperRiskConfig = PaperRiskConfig(),
    ) -> PaperRiskDecision:
        """Re-evaluate risk internally, then append the decision event.

        Callers cannot supply a fabricated approval object to bypass the risk
        engine; the ledger evaluates the intent against the supplied snapshot.
        The host must build that snapshot from this scoped ledger projection.
        """
        if not isinstance(intent, PaperOrderIntent):
            raise PaperLedgerError("intent must be a PaperOrderIntent")
        if not isinstance(portfolio, PaperPortfolioSnapshot):
            raise PaperLedgerError("portfolio must be a PaperPortfolioSnapshot")
        if not isinstance(config, PaperRiskConfig):
            raise PaperLedgerError("config must be a PaperRiskConfig")
        decision = evaluate_paper_order_risk(
            intent,
            portfolio,
            evaluated_at=evaluated_at,
            config=config,
        )
        scope = self._scope()
        event_type = "order_accepted" if decision.approved else "order_rejected"
        metadata = {
            "risk_reasons": list(decision.reasons),
            "risk_evaluated_at": decision.evaluated_at,
            "order_notional": str(decision.order_notional),
            "simulated_only": True,
        }
        with _atomic(self._db):
            opened = self._db.execute(
                f"SELECT 1 FROM {_TABLE} WHERE tenant_id=? AND owner_key=? AND account_id=? "
                "AND event_type='opening_balance' LIMIT 1",
                (scope.tenant_id, scope.owner_key, scope.account_id),
            ).fetchone()
            if not opened:
                raise PaperLedgerError("paper ledger must be opened before recording orders")
            current = self._replay(scope)
            current_positions = {
                position.instrument_id: (position.asset_class, position.quantity, position.market_value)
                for position in current.positions
            }
            supplied_positions = {
                position.instrument.instrument_id: (
                    position.instrument.asset_class, position.quantity, position.market_value
                )
                for position in portfolio.positions
            }
            if (
                portfolio.cash != current.cash
                or portfolio.equity != current.equity
                or supplied_positions != current_positions
            ):
                raise PaperLedgerError("risk snapshot must match the current scoped paper-ledger projection")
            self._insert_event(
                scope,
                event_key="order:" + intent.idempotency_key,
                event_type=event_type,
                order_key=intent.idempotency_key,
                instrument_id=intent.instrument.instrument_id,
                asset_class=intent.instrument.asset_class,
                side=intent.side,
                quantity=intent.quantity,
                price=intent.reference_price,
                fee=Decimal("0"),
                occurred_at=_timestamp(occurred_at),
                source_id=intent.provenance.source_id,
                source_version=intent.provenance.source_version,
                data_status=intent.provenance.data_status,
                metadata=metadata,
            )
        return decision

    def record_fill(
        self,
        intent: PaperOrderIntent,
        *,
        fill_id: str,
        quantity: Decimal,
        price: Decimal,
        fee: Decimal,
        occurred_at: datetime,
    ) -> int:
        if not isinstance(intent, PaperOrderIntent):
            raise PaperLedgerError("intent must be a PaperOrderIntent")
        if not isinstance(fill_id, str) or not fill_id.strip():
            raise PaperLedgerError("fill_id must be non-empty")
        fill_quantity = _decimal(quantity, "fill quantity")
        fill_price = _decimal(price, "fill price")
        fill_fee = _decimal(fee, "fill fee", allow_zero=True)
        scope = self._scope()
        with _atomic(self._db):
            duplicate_fill = self._db.execute(
                f"SELECT 1 FROM {_TABLE} WHERE tenant_id=? AND owner_key=? AND account_id=? AND event_key=?",
                (scope.tenant_id, scope.owner_key, scope.account_id, "fill:" + fill_id),
            ).fetchone()
            if duplicate_fill:
                raise DuplicatePaperEvent("paper ledger event key already exists")
            accepted = self._db.execute(
                f"SELECT side, quantity, price, instrument_id, asset_class, source_id, source_version, data_status, occurred_at FROM {_TABLE} "
                "WHERE tenant_id=? AND owner_key=? AND account_id=? "
                "AND event_type='order_accepted' AND order_key=?",
                (scope.tenant_id, scope.owner_key, scope.account_id, intent.idempotency_key),
            ).fetchone()
            if accepted is None:
                raise PaperLedgerError("a fill requires a previously accepted paper order")
            if (
                accepted[0] != intent.side
                or Decimal(accepted[1]) != intent.quantity
                or Decimal(accepted[2]) != intent.reference_price
                or accepted[3] != intent.instrument.instrument_id
                or accepted[4] != intent.instrument.asset_class
                or accepted[5] != intent.provenance.source_id
                or accepted[6] != intent.provenance.source_version
                or accepted[7] != intent.provenance.data_status
            ):
                raise PaperLedgerError("fill intent does not match the accepted order")
            if fill_fee > fill_quantity * fill_price:
                raise PaperLedgerError("fill fee cannot exceed fill notional")
            if _timestamp(occurred_at) < accepted[8]:
                raise PaperLedgerError("fill cannot precede its accepted order")
            accepted_quantity = Decimal(accepted[1])
            fill_rows = self._db.execute(
                f"SELECT quantity FROM {_TABLE} WHERE tenant_id=? AND owner_key=? AND account_id=? "
                "AND event_type='fill' AND order_key=?",
                (scope.tenant_id, scope.owner_key, scope.account_id, intent.idempotency_key),
            ).fetchall()
            already_filled = sum((Decimal(row[0]) for row in fill_rows), Decimal("0"))
            if already_filled + fill_quantity > accepted_quantity:
                raise PaperLedgerError("cumulative fills cannot exceed the accepted order quantity")
            snapshot = self._replay(scope)
            if intent.side == "buy":
                if fill_quantity * fill_price + fill_fee > snapshot.cash:
                    raise PaperLedgerError("paper fill would overdraw available cash")
            else:
                current = next(
                    (p for p in snapshot.positions if p.instrument_id == intent.instrument.instrument_id),
                    None,
                )
                if current is None or fill_quantity > current.quantity:
                    raise PaperLedgerError("paper sell fill cannot create a short position")
            return self._insert_event(
                scope,
                event_key="fill:" + fill_id,
                event_type="fill",
                order_key=intent.idempotency_key,
                instrument_id=intent.instrument.instrument_id,
                asset_class=intent.instrument.asset_class,
                side=intent.side,
                quantity=fill_quantity,
                price=fill_price,
                fee=fill_fee,
                occurred_at=_timestamp(occurred_at),
                source_id=intent.provenance.source_id,
                source_version=intent.provenance.source_version,
                data_status=intent.provenance.data_status,
                metadata={"fill_id": fill_id, "simulated_only": True},
            )

    def record_mark(
        self,
        instrument: Instrument,
        *,
        price: Decimal,
        provenance,
        occurred_at: datetime,
    ) -> int:
        """Append a validated mark-to-market event for an existing paper position."""
        if not isinstance(instrument, Instrument):
            raise PaperLedgerError("instrument must be an Instrument")
        mark_price = _decimal(price, "mark price")
        from .market_data import MarketDataProvenance
        if not isinstance(provenance, MarketDataProvenance):
            raise PaperLedgerError("provenance must be MarketDataProvenance")
        if provenance.venue != instrument.venue:
            raise PaperLedgerError("mark provenance venue does not match instrument")
        if provenance.data_status not in {"delayed", "live"}:
            raise PaperLedgerError("synthetic or indicative data cannot mark a paper position")
        scope = self._scope()
        observed_key = provenance.observed_at.isoformat()
        with _atomic(self._db):
            snapshot = self._replay(scope)
            position = next(
                (item for item in snapshot.positions if item.instrument_id == instrument.instrument_id),
                None,
            )
            if position is None:
                raise PaperLedgerError("cannot mark an instrument without an open paper position")
            return self._insert_event(
                scope,
                event_key=f"mark:{instrument.instrument_id}:{observed_key}",
                event_type="mark",
                occurred_at=_timestamp(occurred_at),
                instrument_id=instrument.instrument_id,
                asset_class=instrument.asset_class,
                side="mark",
                quantity=position.quantity,
                price=mark_price,
                fee=Decimal("0"),
                source_id=provenance.source_id,
                source_version=provenance.source_version,
                data_status=provenance.data_status,
                metadata={"observed_at": observed_key, "simulated_only": True},
            )

    def has_signal_checkpoint(
        self,
        instrument: Instrument,
        *,
        strategy_version: str,
        signal_at: datetime,
    ) -> bool:
        if not isinstance(instrument, Instrument):
            raise PaperLedgerError("instrument must be an Instrument")
        if not isinstance(strategy_version, str) or not strategy_version.strip():
            raise PaperLedgerError("strategy_version must be non-empty")
        signal_time = _timestamp(signal_at)
        scope = self._scope()
        event_key = f"signal:{strategy_version}:{instrument.instrument_id}:{signal_time}"
        row = self._db.execute(
            f"SELECT 1 FROM {_TABLE} WHERE tenant_id=? AND owner_key=? AND account_id=? AND event_key=?",
            (scope.tenant_id, scope.owner_key, scope.account_id, event_key),
        ).fetchone()
        return row is not None

    def record_signal_checkpoint(
        self,
        instrument: Instrument,
        *,
        strategy_version: str,
        signal_at: datetime,
        occurred_at: datetime,
    ) -> int:
        """Persist an idempotent cursor for one processed strategy signal."""
        if not isinstance(instrument, Instrument):
            raise PaperLedgerError("instrument must be an Instrument")
        if not isinstance(strategy_version, str) or not strategy_version.strip():
            raise PaperLedgerError("strategy_version must be non-empty")
        signal_time = _timestamp(signal_at)
        scope = self._scope()
        with _atomic(self._db):
            return self._insert_event(
                scope,
                event_key=f"signal:{strategy_version}:{instrument.instrument_id}:{signal_time}",
                event_type="signal_checkpoint",
                occurred_at=_timestamp(occurred_at),
                instrument_id=instrument.instrument_id,
                asset_class=instrument.asset_class,
                side="signal",
                metadata={"strategy_version": strategy_version, "signal_at": signal_time},
            )

    def _replay(self, scope: PaperLedgerScope) -> PaperLedgerSnapshot:
        rows = self._db.execute(
            f"SELECT sequence,event_type,order_key,instrument_id,asset_class,side,"
            f"quantity,price,fee,occurred_at,source_id,source_version,data_status,metadata_json "
            f"FROM {_TABLE} WHERE tenant_id=? AND owner_key=? AND account_id=? ORDER BY sequence",
            (scope.tenant_id, scope.owner_key, scope.account_id),
        ).fetchall()
        if not rows or rows[0][1] != "opening_balance":
            raise PaperLedgerError("paper ledger has no opening balance event")
        cash = Decimal(rows[0][7])
        fees_paid = Decimal("0")
        realised_pnl = Decimal("0")
        positions: dict[str, dict[str, object]] = {}
        accepted_orders = rejected_orders = fills = 0
        for row in rows[1:]:
            event_type = row[1]
            if event_type == "signal_checkpoint":
                continue
            if event_type == "order_accepted":
                accepted_orders += 1
                continue
            if event_type == "order_rejected":
                rejected_orders += 1
                continue
            if event_type == "mark":
                instrument_id = row[3]
                existing = positions.get(instrument_id)
                if existing is None:
                    raise PaperLedgerError("mark event requires an open paper position")
                mark_price = Decimal(row[7])
                existing["last_fill_price"] = mark_price
                existing["market_value"] = existing["quantity"] * mark_price
                continue
            if event_type != "fill":
                raise PaperLedgerError("unknown paper ledger event type")
            fills += 1
            instrument_id, asset_class, side = row[3], row[4], row[5]
            quantity, price, fee = Decimal(row[6]), Decimal(row[7]), Decimal(row[8])
            fees_paid += fee
            existing = positions.get(instrument_id)
            if side == "buy":
                total_cost = quantity * price
                if total_cost + fee > cash:
                    raise PaperLedgerError("replayed buy fill would overdraw cash")
                old_quantity = existing["quantity"] if existing else Decimal("0")
                old_average = existing["average_cost"] if existing else Decimal("0")
                new_quantity = old_quantity + quantity
                average_cost = ((old_quantity * old_average) + (quantity * price)) / new_quantity
                cash -= total_cost + fee
                positions[instrument_id] = {
                    "asset_class": asset_class,
                    "quantity": new_quantity,
                    "average_cost": average_cost,
                    "last_fill_price": price,
                    "market_value": new_quantity * price,
                }
            elif side == "sell":
                if existing is None or quantity > existing["quantity"]:
                    raise PaperLedgerError("replayed sell fill would create a short position")
                old_quantity = existing["quantity"]
                average_cost = existing["average_cost"]
                cash += quantity * price - fee
                realised_pnl += (price - average_cost) * quantity - fee
                remaining = old_quantity - quantity
                if remaining == 0:
                    del positions[instrument_id]
                else:
                    positions[instrument_id] = {
                        "asset_class": asset_class,
                        "quantity": remaining,
                        "average_cost": average_cost,
                        "last_fill_price": price,
                        "market_value": remaining * price,
                    }
            else:
                raise PaperLedgerError("paper fill side is invalid")
        position_rows = tuple(
            PaperLedgerPosition(
                instrument_id=instrument_id,
                asset_class=str(item["asset_class"]),
                quantity=item["quantity"],
                average_cost=item["average_cost"],
                last_fill_price=item["last_fill_price"],
                market_value=item["market_value"],
            )
            for instrument_id, item in sorted(positions.items())
        )
        position_value = sum((item.market_value for item in position_rows), Decimal("0"))
        return PaperLedgerSnapshot(
            tenant_id=scope.tenant_id,
            owner_key=scope.owner_key,
            account_id=scope.account_id,
            cash=cash,
            equity=cash + position_value,
            fees_paid=fees_paid,
            realised_pnl=realised_pnl,
            positions=position_rows,
            event_count=len(rows),
            last_sequence=int(rows[-1][0]),
            accepted_orders=accepted_orders,
            rejected_orders=rejected_orders,
            fills=fills,
        )

    def replay(self) -> PaperLedgerSnapshot:
        """Rebuild the scoped account projection from its immutable event log."""
        return self._replay(self._scope())
