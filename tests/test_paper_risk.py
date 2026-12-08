from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from atlas_market import (
    Instrument,
    MarketDataProvenance,
    MarketDataValidationError,
    PaperOrderIntent,
    PaperPortfolioSnapshot,
    PaperPosition,
    PaperRiskConfig,
    evaluate_paper_order_risk,
)


NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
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
EQUITY = Instrument(
    instrument_id="equity:demo.acme",
    symbol="ACME",
    display_name="Acme Demo Equity",
    asset_class="equity",
    venue="DEMO",
    quote_currency="USD",
)


def provenance(*, status="delayed", observed_at=None, venue="DEMO"):
    return MarketDataProvenance(
        source_id="fixture:delayed-test-only",
        source_name="Synthetic test fixture labelled delayed for risk contract tests",
        source_version="1",
        venue=venue,
        observed_at=observed_at or NOW - timedelta(seconds=30),
        data_status=status,
    )


def intent(*, side="buy", quantity="1", price="100", key="order-1",
           status="delayed", observed_at=None, complete=True, instrument=BTC):
    return PaperOrderIntent(
        idempotency_key=key,
        instrument=instrument,
        side=side,
        quantity=Decimal(quantity),
        reference_price=Decimal(price),
        provenance=provenance(status=status, observed_at=observed_at),
        candle_complete=complete,
    )


def portfolio(*, cash="10000", equity="10000", peak="10000", daily_pnl="0",
              positions=(), kill=False, seen=()):
    return PaperPortfolioSnapshot(
        cash=Decimal(cash),
        equity=Decimal(equity),
        peak_equity=Decimal(peak),
        daily_pnl=Decimal(daily_pnl),
        positions=tuple(positions),
        kill_switch_active=kill,
        seen_idempotency_keys=tuple(seen),
    )


def position(instrument=BTC, quantity="10", value="1000"):
    return PaperPosition(instrument, Decimal(quantity), Decimal(value))


def assess(order, state, config=None):
    return evaluate_paper_order_risk(
        order, state, evaluated_at=NOW, config=config or PaperRiskConfig()
    )


def test_fresh_delayed_complete_buy_passes_within_all_limits():
    result = assess(intent(), portfolio())

    assert result.approved is True
    assert result.reasons == ("approved",)
    assert result.order_notional == Decimal("100")
    assert result.projected_gross_exposure == Decimal("100")
    assert result.reduce_only is False


@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [
        ({"status": "synthetic"}, "market_data_quality_not_eligible"),
        ({"status": "indicative"}, "market_data_quality_not_eligible"),
        ({"observed_at": NOW - timedelta(seconds=301)}, "stale_market_data"),
        ({"observed_at": NOW + timedelta(seconds=1)}, "market_data_from_future"),
        ({"complete": False}, "incomplete_market_candle"),
    ],
)
def test_market_data_quality_freshness_and_completeness_fail_closed(kwargs, reason):
    result = assess(intent(**kwargs), portfolio())
    assert result.approved is False
    assert reason in result.reasons


def test_duplicate_idempotency_key_is_rejected():
    result = assess(intent(key="already-used"), portfolio(seen=("already-used",)))

    assert result.approved is False
    assert "duplicate_idempotency_key" in result.reasons


def test_buy_rejects_order_size_cash_and_concentration_breaches():
    too_large = assess(intent(quantity="30"), portfolio())
    no_cash = assess(
        intent(quantity="1"),
        portfolio(cash="50", equity="10000", peak="10000"),
        PaperRiskConfig(max_order_notional="2000", max_position_fraction="1",
                        max_asset_class_fraction="1", max_portfolio_gross_fraction="1"),
    )
    position_cap = assess(
        intent(quantity="2"),
        portfolio(cash="8000", equity="10000", peak="10000",
                  positions=(position(quantity="19", value="1900"),)),
    )

    assert "maximum_order_notional_exceeded" in too_large.reasons
    assert "insufficient_cash" in no_cash.reasons
    assert "maximum_position_concentration_exceeded" in position_cap.reasons


def test_asset_class_and_portfolio_exposure_limits_are_enforced():
    class_cap = assess(
        intent(instrument=ETH),
        portfolio(cash="5000", equity="10000", peak="10000",
                  positions=(position(BTC, quantity="40", value="4000"),)),
        PaperRiskConfig(max_asset_class_fraction="0.40"),
    )
    gross_cap = assess(
        intent(instrument=EQUITY),
        portfolio(cash="2000", equity="10000", peak="10000",
                  positions=(position(BTC, quantity="80", value="8000"),)),
    )

    assert "maximum_asset_class_exposure_exceeded" in class_cap.reasons
    assert "maximum_portfolio_exposure_exceeded" in gross_cap.reasons


def test_daily_loss_drawdown_and_kill_switch_block_new_buys():
    daily_loss = assess(intent(), portfolio(daily_pnl="-201"))
    drawdown = assess(intent(), portfolio(equity="8900", cash="8900", peak="10000"))
    stopped = assess(intent(), portfolio(kill=True))

    assert "daily_loss_limit_reached" in daily_loss.reasons
    assert "maximum_drawdown_reached" in drawdown.reasons
    assert "kill_switch_active" in stopped.reasons


def test_kill_switch_still_allows_reduce_only_sell():
    state = portfolio(
        cash="9000", equity="10000", peak="10000",
        positions=(position(quantity="10", value="1000"),), kill=True,
    )
    result = assess(intent(side="sell", quantity="2"), state)

    assert result.approved is True
    assert result.reduce_only is True
    assert result.projected_position_exposure == Decimal("800")


def test_sell_cannot_create_a_short_position():
    state = portfolio(cash="9000", equity="10000", peak="10000",
                       positions=(position(quantity="2", value="200"),))
    result = assess(intent(side="sell", quantity="3"), state)

    assert result.approved is False
    assert "sell_exceeds_existing_position" in result.reasons


def test_portfolio_snapshot_rejects_inconsistent_equity_and_duplicate_positions():
    with pytest.raises(MarketDataValidationError, match="equal portfolio equity"):
        portfolio(cash="9000", equity="10000", peak="10000",
                  positions=(position(quantity="5", value="500"),))
    with pytest.raises(MarketDataValidationError, match="duplicate instrument"):
        portfolio(cash="8000", equity="10000", peak="10000",
                  positions=(position(), position()))


def test_instrument_and_market_data_venue_must_match():
    with pytest.raises(MarketDataValidationError, match="venue"):
        PaperOrderIntent(
            idempotency_key="bad-venue",
            instrument=BTC,
            side="buy",
            quantity=Decimal("1"),
            reference_price=Decimal("100"),
            provenance=provenance(venue="OTHER"),
            candle_complete=True,
        )


def test_risk_configuration_rejects_unbounded_limits():
    with pytest.raises(MarketDataValidationError, match="must not exceed 1"):
        PaperRiskConfig(max_position_fraction=Decimal("1.1"))
    with pytest.raises(MarketDataValidationError, match="max_market_data_age_seconds"):
        PaperRiskConfig(max_market_data_age_seconds=0)
