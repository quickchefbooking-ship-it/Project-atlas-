import base64
import hashlib
import hmac
import json

import pytest

from atlas_trading.crypto_com_app_readonly import (
    CryptoComAppReadOnlyClient,
    CryptoComAgentKeyError,
    create_signature,
)


def test_signature_uses_timestamp_method_path_and_compact_body():
    secret = "test-secret"
    expected = base64.b64encode(
        hmac.new(secret.encode(), b"123GET/v1/portfolio", hashlib.sha256).digest()
    ).decode()
    assert create_signature(secret, "123", "GET", "/v1/portfolio") == expected


def test_client_signs_allowlisted_get_and_returns_json(monkeypatch):
    captured = {}

    class Response:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, size): return b'{"ok":true,"data":{"total":1}}'

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return Response()

    class Opener:\n        def open(self, request, timeout): return fake_urlopen(request, timeout)\n    monkeypatch.setattr("atlas_trading.crypto_com_app_readonly.build_opener", lambda *a, **k: Opener())
    client = CryptoComAppReadOnlyClient("key", "secret", clock=lambda: 1234)
    result = client.portfolio()

    request = captured["request"]
    assert request.method == "GET"
    assert request.full_url == "https://wapi.crypto.com/v1/portfolio"
    assert request.get_header("Cdc-api-key") == "key"
    assert request.get_header("Cdc-api-timestamp") == "1234"
    assert request.get_header("Cdc-api-signature") == create_signature("secret", "1234", "GET", "/v1/portfolio")
    assert result["data"]["total"] == 1


def test_client_rejects_non_allowlisted_path():
    client = CryptoComAppReadOnlyClient("key", "secret")
    with pytest.raises(ValueError, match="allowlist"):
        client._get("/v1/private/create-order")


def test_client_rejects_bad_credentials_and_non_https():
    with pytest.raises(ValueError):
        CryptoComAppReadOnlyClient("", "secret")
    with pytest.raises(ValueError):
        CryptoComAppReadOnlyClient("key", "secret", base_url="http://example.com")


def test_client_rejects_api_error_payload(monkeypatch):
    class Response:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, size): return b'{"ok":false,"error":"denied","error_message":"not authorised"}'

    class Opener:\n        def open(self, *a, **k): return Response()\n    monkeypatch.setattr("atlas_trading.crypto_com_app_readonly.build_opener", lambda *a, **k: Opener())
    client = CryptoComAppReadOnlyClient("key", "secret")
    with pytest.raises(CryptoComAgentKeyError):
        client.portfolio()
