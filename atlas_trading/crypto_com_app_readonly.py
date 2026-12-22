"""Read-only Crypto.com App Agent Key client.

This is distinct from the unauthenticated Crypto.com Exchange market-data API.
Only explicitly allowlisted GET endpoints are exposed. No order, transfer,
deposit, withdrawal, or other write method exists in this client.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen

DEFAULT_BASE_URL = "https://wapi.crypto.com"
READ_ONLY_PATHS = frozenset({
    "/v1/fiat-account",
    "/v1/crypto-account",
    "/v1/portfolio",
    "/v1/api-keys/current",
    "/v1/transactions",
})
MAX_RESPONSE_BYTES = 1_000_000


class CryptoComAgentKeyError(RuntimeError):
    """Raised when a signed read-only App API request fails."""


def create_signature(secret: str, timestamp: str, method: str, path: str, body: str = "") -> str:
    """Create the documented Base64 HMAC-SHA256 Agent Key signature."""
    if not all(isinstance(value, str) for value in (secret, timestamp, method, path, body)):
        raise TypeError("Signature inputs must be strings.")
    payload = timestamp + method.upper() + path + body
    digest = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).digest()
    return base64.b64encode(digest).decode("ascii")


def _decode_response(raw: bytes) -> dict[str, Any]:
    if len(raw) > MAX_RESPONSE_BYTES:
        raise CryptoComAgentKeyError("Crypto.com response exceeded the size limit.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise CryptoComAgentKeyError("Crypto.com returned invalid JSON.") from None
    if not isinstance(payload, dict):
        raise CryptoComAgentKeyError("Crypto.com response must be a JSON object.")
    if payload.get("ok") is not True:
        raise CryptoComAgentKeyError("Crypto.com rejected the read-only request.")
    return payload


class CryptoComAppReadOnlyClient:
    """Signed read-only client; credentials are supplied only by server env vars."""

    def __init__(self, api_key: str, api_secret: str, *, base_url: str = DEFAULT_BASE_URL,
                 timeout_seconds: float = 8.0, clock=None):
        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError("A server-side Agent Key is required.")
        if not isinstance(api_secret, str) or not api_secret.strip():
            raise ValueError("A server-side Agent Key secret is required.")
        if not isinstance(base_url, str) or not base_url.startswith("https://"):
            raise ValueError("base_url must use HTTPS.")
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)) or not 1 <= timeout_seconds <= 20:
            raise ValueError("timeout_seconds must be between 1 and 20.")
        self._api_key = api_key.strip()
        self._api_secret = api_secret.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = float(timeout_seconds)
        self._clock = clock or (lambda: int(time.time() * 1000))

    @classmethod
    def from_environment(cls):
        """Load credentials from CDC_API_KEY and CDC_API_SECRET, never from request data."""
        return cls(os.getenv("CDC_API_KEY", ""), os.getenv("CDC_API_SECRET", ""))

    def _get(self, path: str) -> dict[str, Any]:
        if path not in READ_ONLY_PATHS:
            raise ValueError("Endpoint is not in the read-only allowlist.")
        timestamp = str(self._clock())
        signature = create_signature(self._api_secret, timestamp, "GET", path, "")
        request = Request(
            self.base_url + path,
            method="GET",
            headers={
                "Accept": "application/json",
                "Cdc-Api-Key": self._api_key,
                "Cdc-Api-Timestamp": timestamp,
                "Cdc-Api-Signature": signature,
                "User-Agent": "AtlasOnePro-CryptoCom-App-ReadOnly/1.0",
            },
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                if getattr(response, "status", 200) != 200:
                    raise CryptoComAgentKeyError("Crypto.com returned an unsuccessful HTTP status.")
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except (URLError, TimeoutError, OSError) as exc:
            raise CryptoComAgentKeyError("Crypto.com account data is temporarily unavailable.") from exc
        return _decode_response(raw)

    def fiat_account(self) -> dict[str, Any]:
        return self._get("/v1/fiat-account")

    def crypto_account(self) -> dict[str, Any]:
        return self._get("/v1/crypto-account")

    def portfolio(self) -> dict[str, Any]:
        return self._get("/v1/portfolio")

    def current_api_key(self) -> dict[str, Any]:
        return self._get("/v1/api-keys/current")

    def transactions(self) -> dict[str, Any]:
        return self._get("/v1/transactions")

    def weekly_trading_limit(self) -> dict[str, Any]:
        """Return the provider response; callers must filter to limit fields only."""
        return self._get("/v1/api-keys/current")
