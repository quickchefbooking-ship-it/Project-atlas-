import uvicorn

import app


def test_development_server_binds_only_to_loopback_even_when_api_auth_is_required(monkeypatch):
    calls = []
    monkeypatch.setattr(app, "API_REQUIRE_AUTH", True)
    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: calls.append((args, kwargs)))

    app.run_server()

    assert len(calls) == 1
    assert calls[0][1]["host"] == "127.0.0.1"
