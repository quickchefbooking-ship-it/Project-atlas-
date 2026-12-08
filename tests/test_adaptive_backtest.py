from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from atlas_market import (
    AdaptiveBacktestConfig,
    AdaptiveStrategyConfig,
    Instrument,
    MarketDataProvenance,
    MarketDataValidationError,
    OHLCVBar,
    run_adaptive_backtest,
)


START = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
INSTRUMENT = Instrument(
    instrument_id="crypto:btc-usd.demo",
    symbol="BTC/USD",
    display_name="Bitcoin / US Dollar",
    asset_class="crypto",
    venue="DEMO",
    quote_currency="USD",
)


def make_bars(closes, *, range_fraction=Decimal("0.005"), incomplete_last=False):
    result = []
    for index, raw in enumerate(closes):
        close = Decimal(str(raw))
        start = START + timedelta(hours=index)
        end = start + timedelta(hours=1)
        provenance = MarketDataProvenance(
            source_id="fixture:backtest-v1",
            source_name="Backtest fixture",
            source_version="1",
            venue=INSTRUMENT.venue,
            observed_at=end + timedelta(minutes=1),
            data_status="synthetic",
        )
        result.append(OHLCVBar(
            instrument_id=INSTRUMENT.instrument_id,
            interval="1h",
            start_at=start,
            end_at=end,
            open=close,
            high=close * (Decimal("1") + range_fraction),
            low=close * (Decimal("1") - range_fraction),
            close=close,
            volume=Decimal("10"),
            complete=not (incomplete_last and index == len(closes) - 1),
            provenance=provenance,
        ))
    return tuple(result)


UP = [100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114]
DOWN = list(reversed(UP))


def test_backtest_is_deterministic_and_explicitly_simulated_only():
    bars = make_bars(UP)
    first = run_adaptive_backtest(bars, instrument=INSTRUMENT)
    second = run_adaptive_backtest(bars, instrument=INSTRUMENT)

    assert first == second
    assert first.data_status == "synthetic"
    assert first.source_id == "fixture:backtest-v1"
    assert first.simulated_only is True
    assert first.live_execution_enabled is False
    assert first.final_equity >= Decimal("0")
    assert first.open_position_quantity >= Decimal("0")


def test_signal_executes_at_next_bar_open_not_signal_bar_close():
    bars = make_bars(UP)
    result = run_adaptive_backtest(bars, instrument=INSTRUMENT)

    assert result.trades or result.open_position_quantity > 0
    first_entry = result.trades[0].entry_at if result.trades else result.open_position_entry_at
    assert first_entry == bars[8].start_at.isoformat()


def test_future_bars_do_not_change_prior_simulated_entry():
    prefix = make_bars(UP[:10])
    extended = make_bars(UP[:10] + [Decimal("500"), Decimal("10"), Decimal("900")])

    prefix_result = run_adaptive_backtest(prefix, instrument=INSTRUMENT)
    extended_result = run_adaptive_backtest(extended, instrument=INSTRUMENT)

    prefix_entry = prefix_result.trades[0].entry_at if prefix_result.trades else prefix_result.open_position_entry_at
    extended_entry = extended_result.trades[0].entry_at if extended_result.trades else extended_result.open_position_entry_at
    assert prefix_entry == extended_entry == prefix[8].start_at.isoformat()


def test_fees_spread_and_slippage_reduce_equity_relative_to_zero_cost_run():
    bars = make_bars(UP)
    no_costs = AdaptiveBacktestConfig(
        initial_cash=Decimal("10000"),
        allocation_fraction=Decimal("0.5"),
        fee_bps=Decimal("0"),
        spread_bps=Decimal("0"),
        slippage_bps=Decimal("0"),
    )
    realistic_costs = AdaptiveBacktestConfig(
        initial_cash=Decimal("10000"),
        allocation_fraction=Decimal("0.5"),
        fee_bps=Decimal("10"),
        spread_bps=Decimal("8"),
        slippage_bps=Decimal("5"),
    )

    free_result = run_adaptive_backtest(bars, instrument=INSTRUMENT, backtest_config=no_costs)
    cost_result = run_adaptive_backtest(bars, instrument=INSTRUMENT, backtest_config=realistic_costs)

    assert cost_result.fees_paid > 0
    assert cost_result.final_equity < free_result.final_equity


def test_high_volatility_series_does_not_open_a_position():
    bars = make_bars(UP, range_fraction=Decimal("0.05"))
    result = run_adaptive_backtest(bars, instrument=INSTRUMENT)

    assert result.closed_trade_count == 0
    assert result.open_position_quantity == 0
    assert result.fees_paid == 0


def test_incomplete_latest_bar_is_excluded():
    bars = make_bars(UP, incomplete_last=True)
    result = run_adaptive_backtest(bars, instrument=INSTRUMENT)

    assert result.bars_used == len(bars) - 1
    assert result.end_at == bars[-2].end_at.isoformat()


def test_insufficient_history_never_opens_a_position():
    result = run_adaptive_backtest(make_bars(UP[:5]), instrument=INSTRUMENT)

    assert result.closed_trade_count == 0
    assert result.open_position_quantity == 0
    assert result.final_equity == result.initial_cash


def test_cost_configuration_rejects_invalid_or_leveraged_inputs():
    with pytest.raises(MarketDataValidationError, match="allocation_fraction"):
        AdaptiveBacktestConfig(allocation_fraction=Decimal("1.1"))
    with pytest.raises(MarketDataValidationError, match="below 100%"):
        AdaptiveBacktestConfig(spread_bps=Decimal("20000"))


def test_instrument_identity_and_venue_must_match_market_data():
    wrong_instrument = Instrument(
        instrument_id="equity:other.demo",
        symbol="OTHER",
        display_name="Other",
        asset_class="equity",
        venue="DEMO",
        quote_currency="USD",
    )
    with pytest.raises(MarketDataValidationError, match="does not match"):
        run_adaptive_backtest(make_bars(UP), instrument=wrong_instrument)


def test_backtest_requires_ordered_validated_market_data():
    bars = list(make_bars(UP))
    bars[1], bars[2] = bars[2], bars[1]
    with pytest.raises(MarketDataValidationError, match="out of order"):
        run_adaptive_backtest(bars, instrument=INSTRUMENT)



def test_downtrend_closes_existing_long_position_at_next_bar_open():
    reversal = make_bars(UP[:12] + [110, 109, 108, 107, 106, 105, 104, 103, 102, 101, 100])
    result = run_adaptive_backtest(reversal, instrument=INSTRUMENT)

    assert result.closed_trade_count == 1
    trade = result.trades[0]
    assert trade.entry_at == reversal[8].start_at.isoformat()
    assert trade.exit_at > trade.entry_at
    assert trade.entry_fee > 0
    assert trade.exit_fee > 0
    assert trade.net_pnl < (trade.exit_price - trade.entry_price) * trade.quantity


def test_downtrend_does_not_create_short_positions():
    result = run_adaptive_backtest(make_bars(DOWN), instrument=INSTRUMENT)

    assert result.closed_trade_count == 0
    assert result.open_position_quantity == 0
    assert result.fees_paid == 0
