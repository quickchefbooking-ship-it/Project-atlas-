"""Unauthenticated Crypto.com Exchange public spot-market data adapter.

This is an Exchange public-market-data source, NOT the Crypto.com App Agent
Key API. It uses no credentials and exposes no private account or trading
operations. It deliberately refuses instruments not confirmed as SPOT.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .research import Candle


DEFAULT_BASE_URL = "https://api.crypto.com/exchange/v1"
TIMEFRAME_MS = {
    "1m": 60_000,
    "5m": 5 * 60_000,
    "15m": 15 * 60_000,
    "30m": 30 * 60_000,
    "1h": 60 * 60_000,
    "2h": 2 * 60 * 60_000,
    "4h": 4 * 60 * 60_000,
    "12h": 12 * 60 * 60_000,
    "1D": 24 * 60 * 60_000,
    "7D": 7 * 24 * 60 * 60_000,
    "14D": 14 * 24 * 60 * 60_000,
}
MAX_CANDLES = 500
MAX_RESPONSE_BYTES = 2 * 1024 * 1024


class MarketDataError(RuntimeError):
    """Raised when public market data cannot be trusted or retrieved."""


@dataclass(frozen=True)
class SpotInstrument:
    symbol: str
    base_currency: str
    quote_currency: str
    tradable: bool


def _positive_decimal(value: Any, field: str, *, allow_zero: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise MarketDataError(f"Invalid {field} value.")
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError):
        raise MarketDataError(f"Invalid {field} value.") from None
    if not math.isfinite(parsed) or (parsed < 0 if allow_zero else parsed <= 0):
        raise MarketDataError(f"Invalid {field} value.")
    return parsed


def _decode_response(raw: bytes) -> dict[str, Any]:
    if len(raw) > MAX_RESPONSE_BYTES:
        raise MarketDataError("Market-data response exceeded the size limit.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise MarketDataError("Market-data response was not valid JSON.") from None
    if not isinstance(payload, dict):
        raise MarketDataError("Market-data response must be a JSON object.")
    code = payload.get("code")
    if str(code) != "0":
        raise MarketDataError("Crypto.com public market-data request returned an error.")
    return payload


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Public market-data requests must never follow server-controlled
        # redirects to an unreviewed host or private network destination.
        return None


def _open_request(request: Request, *, timeout_seconds: float):
    opener = build_opener(_RejectRedirects)
    return opener.open(request, timeout=timeout_seconds)


def _get_json(url: str, *, timeout_seconds: float = 8.0) -> dict[str, Any]:
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "AtlasOnePro-Research/1.0"})
    try:
        with _open_request(request, timeout_seconds=timeout_seconds) as response:
            status = getattr(response, "status", 200)
            if status != 200:
                raise MarketDataError(f"Market-data HTTP status {status}.")
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except (URLError, TimeoutError, OSError) as exc:
        raise MarketDataError("Crypto.com public market data is temporarily unavailable.") from exc
    return _decode_response(raw)


class CryptoComExchangePublicMarketData:
    """Read-only public market-data adapter for confirmed Crypto.com SPOT pairs."""

    def __init__(self, *, base_url: str = DEFAULT_BASE_URL, timeout_seconds: float = 8.0):
        parsed_base = urlparse(base_url) if isinstance(base_url, str) else None
        if (
            parsed_base is None
            or parsed_base.scheme != "https"
            or parsed_base.hostname != "api.crypto.com"
            or parsed_base.path.rstrip("/") != "/exchange/v1"
            or parsed_base.query
            or parsed_base.fragment
        ):
            raise ValueError("base_url must be the allow-listed Crypto.com Exchange HTTPS API base URL.")
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)) or not math.isfinite(timeout_seconds) or not 1 <= timeout_seconds <= 20:
            raise ValueError("timeout_seconds must be between 1 and 20.")
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = float(timeout_seconds)

    def list_spot_instruments(self) -> tuple[SpotInstrument, ...]:
        """Return only instruments explicitly marked SPOT by Exchange metadata."""
        payload = _get_json(f"{self.base_url}/public/get-instruments", timeout_seconds=self.timeout_seconds)
        result = payload.get("result")
        data = result.get("data") if isinstance(result, dict) else None
        if not isinstance(data, list):
            raise MarketDataError("Instrument response did not contain a data list.")
        instruments: list[SpotInstrument] = []
        for item in data:
            if not isinstance(item, dict) or item.get("inst_type") != "CCY_PAIR" or item.get("product_type") != "DIGITAL_CURRENCIES":
                continue
            symbol = item.get("symbol")
            base = item.get("base_ccy")
            quote = item.get("quote_ccy")
            tradable = item.get("tradable")
            if not all(isinstance(value, str) and value for value in (symbol, base, quote)):
                continue
            if type(tradable) is not bool:
                continue
            instruments.append(SpotInstrument(symbol, base, quote, tradable))
        return tuple(sorted(instruments, key=lambda item: item.symbol))

    def fetch_completed_candles(
        self,
        *,
        instrument_name: str,
        timeframe: str,
        count: int = 250,
        end_ts_ms: int,
        start_ts_ms: int | None = None,
    ) -> tuple[Candle, ...]:
        """Fetch validated, completed SPOT candles; timestamps returned in seconds."""
        if not isinstance(instrument_name, str) or not instrument_name.strip() or len(instrument_name) > 64:
            raise ValueError("instrument_name must be a non-empty instrument symbol.")
        if timeframe not in TIMEFRAME_MS:
            raise ValueError("Unsupported timeframe.")
        if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= MAX_CANDLES:
            raise ValueError(f"count must be between 1 and {MAX_CANDLES}.")
        if isinstance(end_ts_ms, bool) or not isinstance(end_ts_ms, int) or end_ts_ms <= 0:
            raise ValueError("end_ts_ms must be a positive Unix timestamp in milliseconds.")
        if start_ts_ms is not None and (
            isinstance(start_ts_ms, bool) or not isinstance(start_ts_ms, int)
            or start_ts_ms <= 0 or start_ts_ms >= end_ts_ms
        ):
            raise ValueError("start_ts_ms must be positive and earlier than end_ts_ms.")

        # Require an explicit SPOT instrument match. Never silently accept a
        # perpetual, futures, margin-only, or unknown instrument symbol.
        available = {item.symbol: item for item in self.list_spot_instruments()}
        instrument = available.get(instrument_name)
        if instrument is None or not instrument.tradable:
            raise MarketDataError("Instrument is not confirmed as a tradable SPOT pair.")

        params = {
            "instrument_name": instrument_name,
            "timeframe": timeframe,
            "count": str(count),
            "end_ts": str(end_ts_ms),
        }
        if start_ts_ms is not None:
            params["start_ts"] = str(start_ts_ms)
        url = f"{self.base_url}/public/get-candlestick?{urlencode(params)}"
        payload = _get_json(url, timeout_seconds=self.timeout_seconds)
        result = payload.get("result")
        if not isinstance(result, dict) or result.get("instrument_name") != instrument_name:
            raise MarketDataError("Candle response instrument did not match the request.")
        rows = result.get("data")
        if not isinstance(rows, list):
            raise MarketDataError("Candle response did not contain a data list.")

        interval_ms = TIMEFRAME_MS[timeframe]
        candles_by_timestamp: dict[int, Candle] = {}
        for row in rows:
            if not isinstance(row, dict):
                raise MarketDataError("Candle row was not an object.")
            timestamp_ms = row.get("t")
            if isinstance(timestamp_ms, bool) or not isinstance(timestamp_ms, (str, int)):
                raise MarketDataError("Candle timestamp was invalid.")
            try:
                timestamp_ms = int(timestamp_ms)
            except (TypeError, ValueError, OverflowError):
                raise MarketDataError("Candle timestamp was invalid.") from None
            if timestamp_ms <= 0 or timestamp_ms % 1000 != 0:
                raise MarketDataError("Candle timestamp must be Unix milliseconds on a whole second.")
            # Only use candles whose full interval ended at or before the
            # caller's as-of timestamp. This prevents partial-candle lookahead.
            if timestamp_ms + interval_ms > end_ts_ms:
                continue
            candle = Candle(
                timestamp=timestamp_ms // 1000,
                open=_positive_decimal(row.get("o"), "open"),
                high=_positive_decimal(row.get("h"), "high"),
                low=_positive_decimal(row.get("l"), "low"),
                close=_positive_decimal(row.get("c"), "close"),
                volume=_positive_decimal(row.get("v"), "volume", allow_zero=True),
            )
            if candle.high < max(candle.open, candle.close, candle.low) or candle.low > min(candle.open, candle.close, candle.high):
                raise MarketDataError("Candle OHLC values were internally inconsistent.")
            if timestamp_ms in candles_by_timestamp:
                raise MarketDataError("Duplicate candle timestamp received.")
            candles_by_timestamp[timestamp_ms] = candle

        ordered = tuple(candles_by_timestamp[key] for key in sorted(candles_by_timestamp))
        if len(ordered) > count:
            ordered = ordered[-count:]
        return ordered
