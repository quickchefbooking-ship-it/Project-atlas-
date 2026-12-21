import json
from urllib.parse import parse_qs, urlparse

import pytest

from atlas_trading.crypto_com_exchange_market_data import (
    CryptoComExchangePublicMarketData,
    MarketDataError,
    _decode_response,
)


class FakeResponse:
    status = 200

    def __init__(self, payload):
        self.raw = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit=-1):
        return self.raw[:limit]


def install_responses(monkeypatch, responses, captured):
    import atlas_trading.crypto_com_exchange_market_data as module

    def fake_urlopen(request, timeout):
        captured.append((request.full_url, timeout))
        if not responses:
            raise AssertionError("Unexpected extra HTTP request")
        return FakeResponse(responses.pop(0))

    monkeypatch.setattr(module, "_open_request", lambda request, timeout_seconds: fake_urlopen(request, timeout_seconds))


def instrument_response():
    return {
        "code": 0,
        "result": {"data": [
            {"symbol": "BTC_USDT", "inst_type": "CCY_PAIR", "product_type": "DIGITAL_CURRENCIES", "base_ccy": "BTC", "quote_ccy": "USDT", "tradable": True},
            {"symbol": "BTCUSD-PERP", "inst_type": "PERPETUAL_SWAP", "base_ccy": "BTC", "quote_ccy": "USD", "tradable": True},
            {"symbol": "ETH_USDT", "inst_type": "CCY_PAIR", "product_type": "DIGITAL_CURRENCIES", "base_ccy": "ETH", "quote_ccy": "USDT", "tradable": False},
        ]}
    }


def candle_response(rows):
    return {"code": "0", "result": {"instrument_name": "BTC_USDT", "data": rows}}


def row(ts, o="100", h="105", l="98", c="103", v="12.5"):
    return {"t": ts, "o": o, "h": h, "l": l, "c": c, "v": v}


def test_lists_only_explicit_spot_instruments(monkeypatch):
    captured = []
    install_responses(monkeypatch, [instrument_response()], captured)
    provider = CryptoComExchangePublicMarketData()
    result = provider.list_spot_instruments()
    assert [item.symbol for item in result] == ["BTC_USDT", "ETH_USDT"]
    assert result[0].tradable is True
    assert result[1].tradable is False


def test_fetches_spot_candles_and_excludes_partial_interval(monkeypatch):
    captured = []
    end = 1_700_000_000_000
    install_responses(monkeypatch, [
        instrument_response(),
        candle_response([row(end - 120_000), row(end - 60_000), row(end - 10_000)]),
    ], captured)
    provider = CryptoComExchangePublicMarketData()
    candles = provider.fetch_completed_candles(
        instrument_name="BTC_USDT", timeframe="1m", count=10, end_ts_ms=end
    )
    assert len(candles) == 2
    assert candles[0].timestamp < candles[1].timestamp
    assert candles[-1].close == 103
    query = parse_qs(urlparse(captured[-1][0]).query)
    assert query["instrument_name"] == ["BTC_USDT"]
    assert query["timeframe"] == ["1m"]


def test_rejects_perpetual_or_unknown_instrument_before_candle_call(monkeypatch):
    captured = []
    install_responses(monkeypatch, [instrument_response()], captured)
    provider = CryptoComExchangePublicMarketData()
    with pytest.raises(MarketDataError, match="tradable SPOT"):
        provider.fetch_completed_candles(
            instrument_name="BTCUSD-PERP", timeframe="1m", count=10, end_ts_ms=1_700_000_000_000
        )
    assert len(captured) == 1


def test_rejects_non_tradable_spot_instrument(monkeypatch):
    captured = []
    install_responses(monkeypatch, [instrument_response()], captured)
    provider = CryptoComExchangePublicMarketData()
    with pytest.raises(MarketDataError, match="tradable SPOT"):
        provider.fetch_completed_candles(
            instrument_name="ETH_USDT", timeframe="1m", count=10, end_ts_ms=1_700_000_000_000
        )


def test_rejects_bad_ohlc_or_duplicate_timestamps(monkeypatch):
    captured = []
    end = 1_700_000_000_000
    install_responses(monkeypatch, [
        instrument_response(),
        candle_response([row(end - 120_000, o="110", h="105")]),
    ], captured)
    provider = CryptoComExchangePublicMarketData()
    with pytest.raises(ValueError):
        provider.fetch_completed_candles(
            instrument_name="BTC_USDT", timeframe="1m", count=10, end_ts_ms=end
        )

    captured = []
    install_responses(monkeypatch, [
        instrument_response(),
        candle_response([row(end - 120_000), row(end - 120_000)]),
    ], captured)
    with pytest.raises(MarketDataError, match="Duplicate"):
        provider.fetch_completed_candles(
            instrument_name="BTC_USDT", timeframe="1m", count=10, end_ts_ms=end
        )


def test_rejects_invalid_request_parameters():
    provider = CryptoComExchangePublicMarketData()
    with pytest.raises(ValueError):
        provider.fetch_completed_candles(
            instrument_name="BTC_USDT", timeframe="3m", count=10, end_ts_ms=1_700_000_000_000
        )
    with pytest.raises(ValueError):
        provider.fetch_completed_candles(
            instrument_name="BTC_USDT", timeframe="1m", count=501, end_ts_ms=1_700_000_000_000
        )


def test_exchange_error_payload_is_rejected_without_leaking_server_message():
    with pytest.raises(MarketDataError, match="returned an error"):
        _decode_response(json.dumps({"code": 42901, "message": "TOO_MANY_REQUESTS"}).encode())


def test_provider_requires_https_and_bounded_timeout():
    with pytest.raises(ValueError):
        CryptoComExchangePublicMarketData(base_url="http://example.com")
    with pytest.raises(ValueError):
        CryptoComExchangePublicMarketData(base_url="https://evil.example/exchange/v1")
    with pytest.raises(ValueError):
        CryptoComExchangePublicMarketData(timeout_seconds=100)


def test_redirect_handler_refuses_all_redirect_targets():
    from atlas_trading.crypto_com_exchange_market_data import _RejectRedirects
    handler = _RejectRedirects()
    assert handler.redirect_request(None, None, 302, "Found", {}, "https://evil.example/") is None
