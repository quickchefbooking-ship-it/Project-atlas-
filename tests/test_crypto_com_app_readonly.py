import base64
import hashlib
import hmac
from urllib.error import HTTPError

import pytest

from atlas_trading.crypto_com_app_readonly import (
    DEFAULT_BASE_URL,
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

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, size):
            return b'{"ok":true,"data":{"total":1}}'

    class Opener:
        def open(self, request, timeout):
            captured["request"] = request
            captured["timeout"] = timeout
            return Response()

    monkeypatch.setattr(
        "atlas_trading.crypto_com_app_readonly.build_opener",
        lambda *args, **kwargs: Opener(),
    )
    client = CryptoComAppReadOnlyClient("key", "secret", clock=lambda: 1234)
    result = client.portfolio()

    request = captured["request"]
    assert request.method == "GET"
    assert request.full_url == DEFAULT_BASE_URL + "/v1/portfolio"
    assert request.get_header("Cdc-api-key") == "key"
    assert request.get_header("Cdc-api-timestamp") == "1234"
    assert request.get_header("Cdc-api-signature") == create_signature(
        "secret", "1234", "GET", "/v1/portfolio"
    )
    assert captured["timeout"] == 8.0
    assert result["data"]["total"] == 1


def test_client_rejects_non_allowlisted_path():
    client = CryptoComAppReadOnlyClient("key", "secret")
    with pytest.raises(ValueError, match="allowlist"):
        client._get("/v1/private/create-order")


def test_client_rejects_bad_credentials():
    with pytest.raises(ValueError):
        CryptoComAppReadOnlyClient("", "secret")
    with pytest.raises(ValueError):
        CryptoComAppReadOnlyClient("key", "")


def test_client_rejects_api_error_payload(monkeypatch):
    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, size):
            return b'{"ok":false,"error":"denied","error_message":"not authorised"}'

    class Opener:
        def open(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr(
        "atlas_trading.crypto_com_app_readonly.build_opener",
        lambda *args, **kwargs: Opener(),
    )
    client = CryptoComAppReadOnlyClient("key", "secret")
    with pytest.raises(CryptoComAgentKeyError):
        client.portfolio()


def test_redirect_is_rejected_without_following(monkeypatch):
    class Opener:
        def open(self, request, timeout):
            raise HTTPError(request.full_url, 302, "redirect", {}, None)

    monkeypatch.setattr(
        "atlas_trading.crypto_com_app_readonly.build_opener",
        lambda *args, **kwargs: Opener(),
    )
    client = CryptoComAppReadOnlyClient("key", "secret")
    with pytest.raises(CryptoComAgentKeyError, match="HTTP status"):
        client.portfolio()


def test_response_size_is_bounded(monkeypatch):
    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, size):
            return b" " * size

    class Opener:
        def open(self, request, timeout):
            return Response()

    monkeypatch.setattr(
        "atlas_trading.crypto_com_app_readonly.build_opener",
        lambda *args, **kwargs: Opener(),
    )
    client = CryptoComAppReadOnlyClient("key", "secret")
    with pytest.raises(CryptoComAgentKeyError, match="size limit"):
        client.portfolio()
