from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from atlas_market import (
    AdaptiveStrategyConfig,
    Instrument,
    MarketDataProvenance,
    MarketDataValidationError,
    OHLCVBar,
    evaluate_adaptive_strategy,
)


START = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)


def make_series(
    closes,
    *,
    asset_class="crypto",
    instrument_id="crypto:btc-usd.demo",
    complete=True,
    range_fraction=Decimal("0.005"),
    source_id="fixture:adaptive-v1",
):
    instrument = Instrument(
        instrument_id=instrument_id,
        symbol="TEST",
        display_name="Test instrument",
        asset_class=asset_class,
        venue="DEMO",
        quote_currency="USD",
    )
    bars = []
    for index, raw_close in enumerate(closes):
        close = Decimal(str(raw_close))
        open_price = close
        high = close * (Decimal("1") + range_fraction)
        low = close * (Decimal("1") - range_fraction)
        start = START + timedelta(hours=index)
        end = start + timedelta(hours=1)
        provenance = MarketDataProvenance(
            source_id=source_id,
            source_name="Deterministic test fixture",
            source_version="1",
            venue=instrument.venue,
            observed_at=end + timedelta(minutes=1),
            data_status="synthetic",
        )
        bars.append(OHLCVBar(
            instrument_id=instrument.instrument_id,
            interval="1h",
            start_at=start,
            end_at=end,
            open=open_price,
            high=high,
            low=low,
            close=close,
            volume=Decimal("10"),
            complete=complete if index == len(closes) - 1 else True,
            provenance=provenance,
        ))
    return tuple(bars)


UP = [100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111]
DOWN = list(reversed(UP))
RANGE = [100, 100.1, 99.9, 100.05, 99.95, 100.02, 99.98, 100.03, 99.97, 100.01, 99.99, 100]


def test_adaptive_strategy_classifies_uptrend_and_is_reproducible():
    bars = make_series(UP)
    first = evaluate_adaptive_strategy(bars)
    second = evaluate_adaptive_strategy(bars)

    assert first == second
    assert first.regime == "trending_up"
    assert first.policy == "momentum_research"
    assert first.bars_used == 12
    assert first.data_status == "synthetic"
    assert first.source_id == "fixture:adaptive-v1"
    assert first.research_only is True
    assert first.execution_enabled is False


def test_adaptive_strategy_classifies_downtrend_without_creating_orders():
    result = evaluate_adaptive_strategy(make_series(DOWN))

    assert result.regime == "trending_down"
    assert result.policy == "momentum_research"
    assert result.execution_enabled is False


def test_high_volatility_takes_precedence_and_selects_risk_off():
    result = evaluate_adaptive_strategy(
        make_series(UP, range_fraction=Decimal("0.05"))
    )

    assert result.regime == "high_volatility"
    assert result.policy == "risk_off"


def test_range_bound_market_selects_mean_reversion_research():
    result = evaluate_adaptive_strategy(
        make_series(RANGE, range_fraction=Decimal("0.001"))
    )

    assert result.regime == "range_bound"
    assert result.policy == "mean_reversion_research"


def test_insufficient_history_and_empty_input_fail_safe_to_observe():
    empty = evaluate_adaptive_strategy(())
    short = evaluate_adaptive_strategy(make_series(UP[:5]))

    assert empty.regime == short.regime == "insufficient_data"
    assert empty.policy == short.policy == "observe"
    assert empty.execution_enabled is False
    assert short.bars_used == 5
    assert short.fast_sma is None


def test_incomplete_latest_candle_is_excluded_from_calculation():
    bars = make_series(UP[:-1] + [Decimal("500")], complete=False)
    result = evaluate_adaptive_strategy(bars)

    assert result.bars_used == 11
    assert result.as_of == bars[-2].end_at.isoformat()
    assert result.fast_sma == sum((bar.close for bar in bars[-4:-1]), Decimal("0")) / Decimal("3")


@pytest.mark.parametrize(
    ("asset_class", "instrument_id"),
    [
        ("equity", "equity:demo.acme"),
        ("etf", "etf:demo.index"),
        ("fx", "fx:eur-usd.demo"),
        ("crypto", "crypto:btc-usd.demo"),
        ("index", "index:demo.global"),
        ("commodity", "commodity:gold.demo"),
    ],
)
def test_same_adaptive_policy_contract_supports_every_market_class(asset_class, instrument_id):
    instrument = Instrument(
        instrument_id=instrument_id,
        symbol="TEST",
        display_name="Test instrument",
        asset_class=asset_class,
        venue="DEMO",
        quote_currency="USD",
    )
    result = evaluate_adaptive_strategy(
        make_series(UP, asset_class=asset_class, instrument_id=instrument_id),
        instrument=instrument,
    )

    assert result.asset_class == asset_class
    assert result.instrument_id == instrument_id
    assert result.regime == "trending_up"
    assert result.execution_enabled is False


def test_mixed_provenance_series_is_rejected_before_strategy_evaluation():
    bars = list(make_series(UP))
    original = bars[-1]
    bad_provenance = MarketDataProvenance(
        source_id="fixture:other",
        source_name="Different fixture",
        source_version="1",
        venue="DEMO",
        observed_at=original.end_at + timedelta(minutes=1),
        data_status="synthetic",
    )
    bars[-1] = OHLCVBar(
        instrument_id=original.instrument_id,
        interval=original.interval,
        start_at=original.start_at,
        end_at=original.end_at,
        open=original.open,
        high=original.high,
        low=original.low,
        close=original.close,
        volume=original.volume,
        complete=original.complete,
        provenance=bad_provenance,
    )

    with pytest.raises(MarketDataValidationError, match="provenance"):
        evaluate_adaptive_strategy(bars)


def test_invalid_strategy_windows_and_thresholds_are_rejected():
    with pytest.raises(MarketDataValidationError, match="fast_window"):
        AdaptiveStrategyConfig(fast_window=8, slow_window=8)
    with pytest.raises(MarketDataValidationError, match="finite positive"):
        AdaptiveStrategyConfig(high_volatility_threshold=Decimal("NaN"))


def test_strategy_requires_validated_ordered_ohlcv_series():
    bars = list(make_series(UP))
    bars[1], bars[2] = bars[2], bars[1]

    with pytest.raises(MarketDataValidationError, match="out of order"):
        evaluate_adaptive_strategy(bars)



def test_instrument_metadata_must_match_series_identity_and_venue():
    wrong_id = Instrument(
        instrument_id="equity:other.demo",
        symbol="OTHER",
        display_name="Other instrument",
        asset_class="equity",
        venue="DEMO",
        quote_currency="USD",
    )
    with pytest.raises(MarketDataValidationError, match="does not match"):
        evaluate_adaptive_strategy(make_series(UP), instrument=wrong_id)

    wrong_venue = Instrument(
        instrument_id="crypto:btc-usd.demo",
        symbol="BTC/USD",
        display_name="Bitcoin / US Dollar",
        asset_class="crypto",
        venue="OTHER",
        quote_currency="USD",
    )
    with pytest.raises(MarketDataValidationError, match="venue"):
        evaluate_adaptive_strategy(make_series(UP), instrument=wrong_venue)
