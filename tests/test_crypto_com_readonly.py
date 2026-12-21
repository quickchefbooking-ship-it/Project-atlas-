import importlib.util
import sys
from pathlib import Path

import pytest

# Load this standard-library-only boundary module directly. Importing the
# atlas_engine package currently triggers unrelated eager imports and a
# pre-existing executor circular import, which this focused suite should not
# need to load.
MODULE_PATH = Path(__file__).resolve().parents[1] / "atlas_engine" / "crypto_com_readonly.py"
SPEC = importlib.util.spec_from_file_location("crypto_com_readonly_under_test", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)

CryptoComAccessDenied = MODULE.CryptoComAccessDenied
CryptoComOperation = MODULE.CryptoComOperation
CryptoComReadOnlyAdapter = MODULE.CryptoComReadOnlyAdapter


_UNSET = object()


class FakeRunner:
    def __init__(self, result=_UNSET):
        self.calls = []
        self.result = {"ok": True, "data": {"balances": []}} if result is _UNSET else result

    def run_read_only(self, operation, argument=None):
        self.calls.append((operation, argument))
        return self.result


def test_adapter_is_disabled_by_default():
    runner = FakeRunner()
    adapter = CryptoComReadOnlyAdapter(runner)
    with pytest.raises(CryptoComAccessDenied):
        adapter.balances()
    assert runner.calls == []


def test_enabled_flag_requires_an_explicit_boolean():
    with pytest.raises(TypeError):
        CryptoComReadOnlyAdapter(FakeRunner(), enabled="false")


def test_operation_enum_is_a_closed_read_only_allowlist():
    assert {operation.value for operation in CryptoComOperation} == {
        "balances_fiat",
        "balances_crypto",
        "balances_all",
        "token_balance",
        "coin_search",
    }


@pytest.mark.parametrize(
    ("scope", "expected"),
    [
        ("fiat", CryptoComOperation.BALANCES_FIAT),
        ("crypto", CryptoComOperation.BALANCES_CRYPTO),
        ("all", CryptoComOperation.BALANCES_ALL),
    ],
)
def test_balance_scope_maps_only_to_readonly_operations(scope, expected):
    runner = FakeRunner()
    adapter = CryptoComReadOnlyAdapter(runner, enabled=True)
    observation = adapter.balances(scope)
    assert observation.provider == "crypto_com"
    assert observation.operation == expected.value
    assert runner.calls == [(expected, None)]


def test_invalid_balance_scope_never_calls_runner():
    runner = FakeRunner()
    adapter = CryptoComReadOnlyAdapter(runner, enabled=True)
    with pytest.raises(CryptoComAccessDenied):
        adapter.balances("withdraw")
    assert runner.calls == []


def test_token_symbol_is_normalized_and_validated():
    runner = FakeRunner()
    adapter = CryptoComReadOnlyAdapter(runner, enabled=True)
    adapter.token_balance("btc")
    assert runner.calls == [(CryptoComOperation.TOKEN_BALANCE, "BTC")]
    for invalid in ("BTC; rm -rf /", "", "B" * 16):
        with pytest.raises(ValueError):
            adapter.token_balance(invalid)
    assert len(runner.calls) == 1


def test_coin_search_rejects_empty_and_oversized_input():
    runner = FakeRunner()
    adapter = CryptoComReadOnlyAdapter(runner, enabled=True)
    with pytest.raises(ValueError):
        adapter.search_coins(" ")
    with pytest.raises(ValueError):
        adapter.search_coins("x" * 101)
    assert runner.calls == []


@pytest.mark.parametrize("method", ["execute", "withdraw", "transfer", "revoke_key"])
def test_all_mutating_operations_are_denied_without_calling_runner(method):
    runner = FakeRunner()
    adapter = CryptoComReadOnlyAdapter(runner, enabled=True)
    with pytest.raises(CryptoComAccessDenied):
        getattr(adapter, method)()
    assert runner.calls == []


@pytest.mark.parametrize("result", [{"ok": False, "data": {}}, {"ok": True, "data": []}, None])
def test_invalid_runner_responses_fail_closed(result):
    adapter = CryptoComReadOnlyAdapter(FakeRunner(result), enabled=True)
    with pytest.raises(RuntimeError):
        adapter.balances()


def test_runner_exception_is_sanitized():
    class LeakyRunner:
        def run_read_only(self, operation, argument=None):
            raise RuntimeError("failed with CDC_API_SECRET=do-not-leak")

    adapter = CryptoComReadOnlyAdapter(LeakyRunner(), enabled=True)
    with pytest.raises(RuntimeError) as exc:
        adapter.balances()
    assert "do-not-leak" not in str(exc.value)
