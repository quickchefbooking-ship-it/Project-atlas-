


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
