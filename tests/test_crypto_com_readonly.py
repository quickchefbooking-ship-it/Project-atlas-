import pytest

from atlas_engine.crypto_com_readonly import (
    CryptoComAccessDenied,
    CryptoComOperation,
    CryptoComReadOnlyAdapter,
)


class FakeRunner:
    def __init__(self, result=None):
        self.calls = []
        self.result = result or {"ok": True, "data": {"balances": []}}

    def run_read_only(self, operation, argument=None):
        self.calls.append((operation, argument))
        return self.result


def test_adapter_is_disabled_by_default():
    runner = FakeRunner()
    adapter = CryptoComReadOnlyAdapter(runner)
    with pytest.raises(CryptoComAccessDenied):
        adapter.balances()
    assert runner.calls == []


def test_balance_scope_maps_only_to_readonly_operations():
    runner = FakeRunner()
    adapter = CryptoComReadOnlyAdapter(runner, enabled=True)
    observation = adapter.balances("crypto")
    assert observation.provider == "crypto_com"
    assert observation.operation == "balances_crypto"
    assert runner.calls == [(CryptoComOperation.BALANCES_CRYPTO, None)]


def test_token_symbol_is_normalized_and_validated():
    runner = FakeRunner()
    adapter = CryptoComReadOnlyAdapter(runner, enabled=True)
    adapter.token_balance("btc")
    assert runner.calls == [(CryptoComOperation.TOKEN_BALANCE, "BTC")]
    with pytest.raises(ValueError):
        adapter.token_balance("BTC; rm -rf /")


def test_coin_search_rejects_empty_and_oversized_input():
    adapter = CryptoComReadOnlyAdapter(FakeRunner(), enabled=True)
    with pytest.raises(ValueError):
        adapter.search_coins(" ")
    with pytest.raises(ValueError):
        adapter.search_coins("x" * 101)


@pytest.mark.parametrize("method", ["execute", "withdraw", "transfer", "revoke_key"])
def test_all_mutating_operations_are_denied(method):
    adapter = CryptoComReadOnlyAdapter(FakeRunner(), enabled=True)
    with pytest.raises(CryptoComAccessDenied):
        getattr(adapter, method)()


def test_invalid_runner_response_fails_closed():
    adapter = CryptoComReadOnlyAdapter(FakeRunner({"ok": False, "data": {}}), enabled=True)
    with pytest.raises(RuntimeError):
        adapter.balances()


def test_malformed_payload_fails_closed():
    adapter = CryptoComReadOnlyAdapter(FakeRunner({"ok": True, "data": []}), enabled=True)
    with pytest.raises(RuntimeError):
        adapter.balances()
