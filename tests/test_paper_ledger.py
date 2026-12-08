import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from atlas_market import (
    Instrument,
    MarketDataProvenance,
    PaperLedgerError,
    PaperLedgerScope,
    PaperLedgerStore,
    PaperOrderIntent,
    PaperPortfolioSnapshot,
    PaperPosition,
)


NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
SCOPE = PaperLedgerScope("tenant-a", "owner-a", "paper-account-a")
BTC = Instrument(
    instrument_id="crypto:btc-usd.demo",
    symbol="BTC/USD",
    display_name="Bitcoin / US Dollar",
    asset_class="crypto",
    venue="DEMO",
    quote_currency="USD",
)


def make_store(scope=SCOPE):
    db = sqlite3.connect(":memory:")
    PaperLedgerStore.initialize_schema(db)
    return db, PaperLedgerStore(db, scope_provider=lambda: scope)


def make_intent(side="buy", quantity="1", price="100", key="order-1"):
    provenance = MarketDataProvenance(
        source_id="fixture:paper-ledger-test",
        source_name="Paper ledger test fixture",
        source_version="1",
        venue="DEMO",
        observed_at=NOW - timedelta(seconds=10),
        data_status="delayed",
    )
    return PaperOrderIntent(
        idempotency_key=key,
        instrument=BTC,
        side=side,
        quantity=Decimal(quantity),
        reference_price=Decimal(price),
        provenance=provenance,
        candle_complete=True,
    )


def make_portfolio(store, *, kill=False):
    snapshot = store.replay()
    return PaperPortfolioSnapshot(
        cash=snapshot.cash,
        equity=snapshot.equity,
        peak_equity=snapshot.equity,
        daily_pnl=Decimal("0"),
        positions=tuple(
            PaperPosition(
                BTC,
                position.quantity,
                position.market_value,
            )
            for position in snapshot.positions
        ),
        kill_switch_active=kill,
    )


def record_decision(store, order, *, kill=False):
    return store.record_risk_decision(
        order,
        make_portfolio(store, kill=kill),
        evaluated_at=NOW,
        occurred_at=NOW,
    )


def open_account(store):
    store.open_ledger(Decimal("10000"), occurred_at=NOW)


def test_append_only_ledger_replays_buy_fill_and_reconciles_cash_equity():
    db, store = make_store()
    open_account(store)
    order = make_intent()
    record_decision(store, order)
    store.record_fill(
        order, fill_id="fill-1", quantity=Decimal("1"),
        price=Decimal("101"), fee=Decimal("1"), occurred_at=NOW,
    )

    first = store.replay()
    second = store.replay()

    assert first == second
    assert first.cash == Decimal("9898")
    assert first.equity == Decimal("9999")
    assert first.fees_paid == Decimal("1")
    assert first.positions[0].quantity == Decimal("1")
    assert first.positions[0].average_cost == Decimal("101")
    assert first.accepted_orders == 1
    assert first.fills == 1
    assert first.simulated_only is True
    assert first.live_execution_enabled is False
    db.close()


def test_rejected_risk_decision_is_audited_but_cannot_be_filled():
    db, store = make_store()
    open_account(store)
    order = make_intent()
    record_decision(store, order, kill=True)

    snapshot = store.replay()
    assert snapshot.rejected_orders == 1
    assert snapshot.accepted_orders == 0
    assert snapshot.cash == Decimal("10000")
    with pytest.raises(PaperLedgerError, match="previously accepted"):
        store.record_fill(
            order, fill_id="fill-rejected", quantity=Decimal("1"),
            price=Decimal("100"), fee=Decimal("0"), occurred_at=NOW,
        )
    db.close()


def test_order_and_fill_idempotency_prevent_duplicate_events():
    db, store = make_store()
    open_account(store)
    order = make_intent()
    record_decision(store, order)
    with pytest.raises(PaperLedgerError, match="already exists"):
        record_decision(store, order)
    store.record_fill(
        order, fill_id="fill-unique", quantity=Decimal("1"),
        price=Decimal("100"), fee=Decimal("0"), occurred_at=NOW,
    )
    with pytest.raises(PaperLedgerError, match="already exists"):
        store.record_fill(
            order, fill_id="fill-unique", quantity=Decimal("1"),
            price=Decimal("100"), fee=Decimal("0"), occurred_at=NOW,
        )
    db.close()


def test_partial_fills_cannot_exceed_accepted_order_quantity():
    db, store = make_store()
    open_account(store)
    order = make_intent(quantity="2")
    record_decision(store, order)
    store.record_fill(
        order, fill_id="partial-1", quantity=Decimal("1"),
        price=Decimal("100"), fee=Decimal("0"), occurred_at=NOW,
    )
    with pytest.raises(PaperLedgerError, match="cannot exceed"):
        store.record_fill(
            order, fill_id="partial-2", quantity=Decimal("1.1"),
            price=Decimal("100"), fee=Decimal("0"), occurred_at=NOW,
        )
    db.close()


def test_buy_fill_cannot_overdraw_paper_cash():
    db, store = make_store()
    open_account(store)
    order = make_intent(quantity="1")
    record_decision(store, order)
    with pytest.raises(PaperLedgerError, match="overdraw"):
        store.record_fill(
            order, fill_id="too-expensive", quantity=Decimal("1"),
            price=Decimal("10001"), fee=Decimal("0"), occurred_at=NOW,
        )
    db.close()


def test_sell_fill_cannot_create_short_position():
    db, store = make_store()
    open_account(store)
    order = make_intent(side="sell", quantity="1")
    decision = record_decision(store, order)

    assert decision.approved is False
    assert "sell_exceeds_existing_position" in decision.reasons
    with pytest.raises(PaperLedgerError, match="previously accepted"):
        store.record_fill(
            order, fill_id="short-attempt", quantity=Decimal("1"),
            price=Decimal("100"), fee=Decimal("0"), occurred_at=NOW,
        )
    db.close()


def test_sell_fill_reduces_existing_position_and_records_realised_pnl():
    db, store = make_store()
    open_account(store)
    buy = make_intent(quantity="2", price="100", key="buy-1")
    record_decision(store, buy)
    store.record_fill(
        buy, fill_id="buy-fill", quantity=Decimal("2"),
        price=Decimal("100"), fee=Decimal("2"), occurred_at=NOW,
    )
    sell = make_intent(side="sell", quantity="1", price="100", key="sell-1")
    record_decision(store, sell)
    store.record_fill(
        sell, fill_id="sell-fill", quantity=Decimal("1"),
        price=Decimal("110"), fee=Decimal("1"), occurred_at=NOW,
    )

    snapshot = store.replay()
    assert snapshot.positions[0].quantity == Decimal("1")
    assert snapshot.positions[0].average_cost == Decimal("100")
    assert snapshot.cash == Decimal("9907")
    assert snapshot.realised_pnl == Decimal("9")
    assert snapshot.fees_paid == Decimal("3")
    db.close()


def test_partial_fill_replay_is_deterministic_after_reopening_connection(tmp_path):
    db_path = tmp_path / "paper-ledger.sqlite"
    db = sqlite3.connect(str(db_path))
    PaperLedgerStore.initialize_schema(db)
    store = PaperLedgerStore(db, scope_provider=lambda: SCOPE)
    open_account(store)
    order = make_intent(quantity="2")
    record_decision(store, order)
    store.record_fill(
        order, fill_id="part-a", quantity=Decimal("1"),
        price=Decimal("100"), fee=Decimal("0"), occurred_at=NOW,
    )
    before = store.replay()
    db.close()

    reopened_db = sqlite3.connect(str(db_path))
    reopened = PaperLedgerStore(reopened_db, scope_provider=lambda: SCOPE)
    after = reopened.replay()
    assert before == after
    assert after.positions[0].quantity == Decimal("1")
    reopened_db.close()


def test_scope_provider_is_mandatory_and_isolates_accounts():
    db = sqlite3.connect(":memory:")
    PaperLedgerStore.initialize_schema(db)
    with pytest.raises(PaperLedgerError, match="scope_provider"):
        PaperLedgerStore(db, scope_provider=None)

    first_scope = PaperLedgerScope("tenant-a", "owner-a", "account-a")
    second_scope = PaperLedgerScope("tenant-b", "owner-b", "account-b")
    first = PaperLedgerStore(db, scope_provider=lambda: first_scope)
    second = PaperLedgerStore(db, scope_provider=lambda: second_scope)
    first.open_ledger(Decimal("1000"), occurred_at=NOW)
    second.open_ledger(Decimal("2000"), occurred_at=NOW)

    assert first.replay().cash == Decimal("1000")
    assert second.replay().cash == Decimal("2000")
    db.close()


def test_store_requires_opening_balance_before_order_and_schema_is_explicit():
    db = sqlite3.connect(":memory:")
    store = PaperLedgerStore(db, scope_provider=lambda: SCOPE)
    order = make_intent()
    empty_state = PaperPortfolioSnapshot(
        cash=Decimal("10000"),
        equity=Decimal("10000"),
        peak_equity=Decimal("10000"),
        daily_pnl=Decimal("0"),
    )
    with pytest.raises(sqlite3.OperationalError):
        store.record_risk_decision(
            order, empty_state, evaluated_at=NOW, occurred_at=NOW
        )

    # Explicit initialization is required; the constructor itself does not mutate schema.
    PaperLedgerStore.initialize_schema(db)
    with pytest.raises(PaperLedgerError, match="must be opened"):
        store.record_risk_decision(
            order, empty_state, evaluated_at=NOW, occurred_at=NOW
        )
    db.close()



def test_database_triggers_enforce_append_only_events():
    db, store = make_store()
    open_account(store)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute(
            "UPDATE atlas_paper_ledger_events SET metadata_json='{}' "
            "WHERE event_type='opening_balance'"
        )
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute(
            "DELETE FROM atlas_paper_ledger_events WHERE event_type='opening_balance'"
        )
    db.rollback()
    assert store.replay().cash == Decimal("10000")
    db.close()


def test_risk_snapshot_must_match_current_scoped_ledger_projection():
    db, store = make_store()
    open_account(store)
    order = make_intent()
    forged = PaperPortfolioSnapshot(
        cash=Decimal("1000000"),
        equity=Decimal("1000000"),
        peak_equity=Decimal("1000000"),
        daily_pnl=Decimal("0"),
    )
    with pytest.raises(PaperLedgerError, match="must match"):
        store.record_risk_decision(
            order, forged, evaluated_at=NOW, occurred_at=NOW
        )
    db.close()




def test_mark_to_market_events_update_position_value_without_changing_cash():
    db, store = make_store()
    open_account(store)
    order = make_intent()
    record_decision(store, order)
    store.record_fill(
        order, fill_id="mark-buy", quantity=Decimal("1"),
        price=Decimal("100"), fee=Decimal("1"), occurred_at=NOW,
    )
    mark_provenance = MarketDataProvenance(
        source_id="fixture:mark-test",
        source_name="Delayed mark fixture",
        source_version="1",
        venue="DEMO",
        observed_at=NOW + timedelta(minutes=1),
        data_status="delayed",
    )
    store.record_mark(
        BTC, price=Decimal("120"), provenance=mark_provenance,
        occurred_at=NOW + timedelta(minutes=1),
    )
    snapshot = store.replay()

    assert snapshot.cash == Decimal("9899")
    assert snapshot.positions[0].market_value == Decimal("120")
    assert snapshot.positions[0].last_fill_price == Decimal("120")
    assert snapshot.equity == Decimal("10019")
    with pytest.raises(PaperLedgerError, match="append-only|already exists"):
        store.record_mark(
            BTC, price=Decimal("120"), provenance=mark_provenance,
            occurred_at=NOW + timedelta(minutes=1),
        )
    db.close()


def test_synthetic_data_cannot_mark_an_existing_paper_position():
    db, store = make_store()
    open_account(store)
    order = make_intent()
    record_decision(store, order)
    store.record_fill(
        order, fill_id="mark-buy-synthetic", quantity=Decimal("1"),
        price=Decimal("100"), fee=Decimal("0"), occurred_at=NOW,
    )
    synthetic = MarketDataProvenance(
        source_id="fixture:synthetic",
        source_name="Synthetic-only fixture",
        source_version="1",
        venue="DEMO",
        observed_at=NOW + timedelta(minutes=1),
        data_status="synthetic",
    )
    with pytest.raises(PaperLedgerError, match="synthetic or indicative"):
        store.record_mark(
            BTC, price=Decimal("120"), provenance=synthetic,
            occurred_at=NOW + timedelta(minutes=1),
        )
    db.close()
