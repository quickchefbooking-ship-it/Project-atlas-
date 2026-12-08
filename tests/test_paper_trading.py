import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from atlas_market import (
    AdaptiveStrategyConfig,
    Instrument,
    MarketDataProvenance,
    OHLCVBar,
    PaperLedgerScope,
    PaperLedgerStore,
    PaperTradingConfig,
    PaperTradingService,
)


START = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
BTC = Instrument(
    instrument_id="crypto:btc-usd.demo",
    symbol="BTC/USD",
    display_name="Bitcoin / US Dollar",
    asset_class="crypto",
    venue="DEMO",
    quote_currency="USD",
)
ETH = Instrument(
    instrument_id="crypto:eth-usd.demo",
    symbol="ETH/USD",
    display_name="Ether / US Dollar",
    asset_class="crypto",
    venue="DEMO",
    quote_currency="USD",
)
UP = [100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111]
REVERSAL = UP + [110, 109, 108, 107, 106, 105, 104, 103, 102, 101, 100]


def make_bars(instrument, closes, *, data_status="delayed"):
    bars = []
    for index, raw in enumerate(closes):
        close = Decimal(str(raw))
        start = START + timedelta(hours=index)
        end = start + timedelta(hours=1)
        provenance = MarketDataProvenance(
            source_id="fixture:paper-service",
            source_name="Paper service test fixture (not a live feed)",
            source_version="1",
            venue=instrument.venue,
            observed_at=end + timedelta(minutes=1),
            data_status=data_status,
        )
        bars.append(OHLCVBar(
            instrument_id=instrument.instrument_id,
            interval="1h",
            start_at=start,
            end_at=end,
            open=close,
            high=close * Decimal("1.005"),
            low=close * Decimal("0.995"),
            close=close,
            volume=Decimal("10"),
            complete=True,
            provenance=provenance,
        ))
    return tuple(bars)


def make_store():
    db = sqlite3.connect(":memory:")
    PaperLedgerStore.initialize_schema(db)
    store = PaperLedgerStore(
        db,
        scope_provider=lambda: PaperLedgerScope("tenant-paper", "owner-paper", "account-paper"),
    )
    store.open_ledger(Decimal("10000"), occurred_at=START)
    return db, store


def test_end_to_end_adaptive_strategy_risk_and_ledger_open_and_close_position():
    db, store = make_store()
    bars = make_bars(BTC, REVERSAL)
    service = PaperTradingService(store)
    result = service.run(
        {BTC.instrument_id: bars},
        instruments={BTC.instrument_id: BTC},
    )

    assert result.accepted_orders == 2
    assert result.rejected_orders == 0
    assert result.fills == 2
    assert result.final_snapshot.positions == ()
    assert result.final_snapshot.fees_paid > 0
    assert result.simulated_only is True
    assert result.live_execution_enabled is False
    assert result.actions[0].side == "buy"
    assert result.actions[0].execution_at == bars[8].start_at.isoformat()
    assert result.actions[-1].side == "sell"
    db.close()


def test_multi_asset_service_uses_one_portfolio_risk_snapshot():
    db, store = make_store()
    service = PaperTradingService(store)
    result = service.run(
        {
            BTC.instrument_id: make_bars(BTC, UP),
            ETH.instrument_id: make_bars(ETH, UP),
        },
        instruments={BTC.instrument_id: BTC, ETH.instrument_id: ETH},
    )

    assert result.accepted_orders == 2
    assert result.fills == 2
    assert len(result.final_snapshot.positions) == 2
    assert {p.asset_class for p in result.final_snapshot.positions} == {"crypto"}
    db.close()


def test_synthetic_fixture_is_rejected_by_risk_and_never_filled():
    db, store = make_store()
    service = PaperTradingService(store)
    result = service.run(
        {BTC.instrument_id: make_bars(BTC, UP, data_status="synthetic")},
        instruments={BTC.instrument_id: BTC},
    )

    assert result.fills == 0
    assert result.rejected_orders > 0
    assert result.final_snapshot.positions == ()
    db.close()


def test_kill_switch_blocks_new_entries():
    db, store = make_store()
    service = PaperTradingService(store, config=PaperTradingConfig(kill_switch_active=True))
    result = service.run(
        {BTC.instrument_id: make_bars(BTC, UP)},
        instruments={BTC.instrument_id: BTC},
    )

    assert result.accepted_orders == 0
    assert result.rejected_orders > 0
    assert result.fills == 0
    db.close()


def test_repeated_batch_replay_skips_already_processed_signals():
    db, store = make_store()
    service = PaperTradingService(store)
    market_data = {BTC.instrument_id: make_bars(BTC, REVERSAL)}
    instruments = {BTC.instrument_id: BTC}

    first = service.run(market_data, instruments=instruments)
    event_count = first.final_snapshot.event_count
    second = service.run(market_data, instruments=instruments)

    assert first.fills == 2
    assert second.fills == 0
    assert second.duplicate_signals_skipped > 0
    assert second.final_snapshot.event_count == event_count
    db.close()


def test_missing_instrument_metadata_fails_closed():
    db, store = make_store()
    service = PaperTradingService(store)
    try:
        service.run({BTC.instrument_id: make_bars(BTC, UP)}, instruments={})
        assert False, "missing instrument metadata should fail"
    except Exception as exc:
        assert "missing canonical instrument metadata" in str(exc)
    db.close()


def test_incomplete_candles_are_excluded_from_strategy_and_execution():
    db, store = make_store()
    complete = list(make_bars(BTC, UP))
    last = complete[-1]
    complete[-1] = OHLCVBar(
        instrument_id=last.instrument_id,
        interval=last.interval,
        start_at=last.start_at,
        end_at=last.end_at,
        open=last.open,
        high=last.high,
        low=last.low,
        close=last.close,
        volume=last.volume,
        complete=False,
        provenance=last.provenance,
    )
    result = PaperTradingService(store).run(
        {BTC.instrument_id: tuple(complete)},
        instruments={BTC.instrument_id: BTC},
    )

    assert result.fills == 1
    assert result.final_snapshot.positions
    db.close()
