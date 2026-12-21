import hashlib
import json
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BOUNDARY_PATH = ROOT / "atlas_engine" / "crypto_com_readonly.py"
spec = importlib.util.spec_from_file_location("crypto_com_readonly_under_test", BOUNDARY_PATH)
boundary = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = boundary
sys.modules["crypto_com_readonly"] = boundary
spec.loader.exec_module(boundary)

RUNNER_PATH = ROOT / "atlas_engine" / "crypto_com_subprocess_runner.py"
runner_spec = importlib.util.spec_from_file_location("crypto_com_subprocess_runner_under_test", RUNNER_PATH)
runner_module = importlib.util.module_from_spec(runner_spec)
sys.modules[runner_spec.name] = runner_module
runner_spec.loader.exec_module(runner_module)

CryptoComOperation = boundary.CryptoComOperation
CryptoComAccessDenied = boundary.CryptoComAccessDenied
CryptoComSubprocessRunner = runner_module.CryptoComSubprocessRunner
CryptoComRunnerError = runner_module.CryptoComRunnerError
PINNED = runner_module.PINNED_UPSTREAM_COMMIT


class MemorySecrets:
    def __init__(self):
        self.reads = []

    def get_secret(self, name):
        self.reads.append(name)
        return {"CDC_API_KEY": "unit-test-key", "CDC_API_SECRET": "unit-test-secret"}[name]


def build_runner(tmp_path, script_body=None, *, timeout=2.0):
    root = tmp_path / "skill"
    (root / "scripts").mkdir(parents=True)
    account = root / "scripts" / "account.ts"
    coins = root / "scripts" / "coins.ts"
    account.write_text("// reviewed fixture account source", encoding="utf-8")
    coins.write_text("// reviewed fixture coins source", encoding="utf-8")
    hashes = {
        "scripts/account.ts": hashlib.sha256(account.read_bytes()).hexdigest(),
        "scripts/coins.ts": hashlib.sha256(coins.read_bytes()).hexdigest(),
    }
    fake = tmp_path / "fake_tsx.py"
    fake.write_text(
        "#!" + sys.executable + "\n" +
        "import json, os, sys\n" +
        (script_body or "print(json.dumps({'ok': True, 'data': {'argv': sys.argv[1:], 'has_key': bool(os.getenv('CDC_API_KEY'))}}))\n"),
        encoding="utf-8",
    )
    fake.chmod(0o700)
    secrets = MemorySecrets()
    runner = CryptoComSubprocessRunner(
        skill_root=root,
        tsx_executable=fake,
        secret_store=secrets,
        upstream_commit=PINNED,
        file_sha256=hashes,
        timeout_seconds=timeout,
    )
    return runner, secrets, root, fake, hashes


def test_runner_maps_only_fixed_balance_command(tmp_path):
    runner, secrets, root, _, _ = build_runner(tmp_path)
    result = runner.run_read_only(CryptoComOperation.BALANCES_FIAT)
    assert result["ok"] is True
    assert result["data"]["argv"] == [str(root / "scripts" / "account.ts"), "balances", "fiat"]
    assert result["data"]["has_key"] is True
    assert secrets.reads == ["CDC_API_KEY", "CDC_API_SECRET"]


def test_coin_search_json_is_built_internally_and_shell_metacharacters_stay_data(tmp_path):
    runner, _, root, _, _ = build_runner(tmp_path)
    result = runner.run_read_only(CryptoComOperation.COIN_SEARCH, "BTC; echo unsafe")
    argv = result["data"]["argv"]
    assert argv[:2] == [str(root / "scripts" / "coins.ts"), "search"]
    assert json.loads(argv[2]) == {
        "keyword": "BTC; echo unsafe", "sort_by": "rank",
        "sort_direction": "asc", "native_currency": "USD", "page_size": 10,
    }


def test_invalid_or_unrecognised_operation_never_reads_secrets_or_spawns(tmp_path, monkeypatch):
    runner, secrets, _, _, _ = build_runner(tmp_path)
    def forbidden(*args, **kwargs):
        raise AssertionError("subprocess must not be started")
    monkeypatch.setattr(runner_module.subprocess, "Popen", forbidden)
    with pytest.raises(CryptoComAccessDenied):
        runner.run_read_only("withdraw")
    with pytest.raises(ValueError):
        runner.run_read_only(CryptoComOperation.TOKEN_BALANCE, "BTC;bad")
    assert secrets.reads == []


def test_upstream_hash_mismatch_fails_configuration(tmp_path):
    _, secrets, root, fake, hashes = build_runner(tmp_path)
    hashes["scripts/account.ts"] = "0" * 64
    with pytest.raises(runner_module.CryptoComRunnerConfigurationError):
        CryptoComSubprocessRunner(skill_root=root, tsx_executable=fake, secret_store=secrets,
                                  upstream_commit=PINNED, file_sha256=hashes)


def test_unreviewed_upstream_commit_fails_configuration(tmp_path):
    _, secrets, root, fake, hashes = build_runner(tmp_path)
    with pytest.raises(runner_module.CryptoComRunnerConfigurationError):
        CryptoComSubprocessRunner(skill_root=root, tsx_executable=fake, secret_store=secrets,
                                  upstream_commit="main", file_sha256=hashes)


def test_nonzero_exit_does_not_expose_stderr_or_credentials(tmp_path):
    runner, _, _, _, _ = build_runner(tmp_path, "import sys\nsys.stderr.write('unit-test-secret')\nsys.exit(2)\n")
    with pytest.raises(CryptoComRunnerError) as exc:
        runner.run_read_only(CryptoComOperation.BALANCES_ALL)
    assert "unit-test-secret" not in str(exc.value)


def test_invalid_json_fails_closed(tmp_path):
    runner, _, _, _, _ = build_runner(tmp_path, "print('not-json')\n")
    with pytest.raises(CryptoComRunnerError):
        runner.run_read_only(CryptoComOperation.BALANCES_ALL)


def test_timeout_kills_process(tmp_path):
    runner, _, _, _, _ = build_runner(tmp_path, "import time\ntime.sleep(5)\n", timeout=0.1)
    with pytest.raises(CryptoComRunnerError, match="timed out"):
        runner.run_read_only(CryptoComOperation.BALANCES_ALL)


def test_adapter_boundary_can_use_concrete_runner_but_remains_disabled(tmp_path):
    runner, _, _, _, _ = build_runner(tmp_path)
    adapter = boundary.CryptoComReadOnlyAdapter(runner)
    with pytest.raises(CryptoComAccessDenied):
        adapter.balances()

def test_stdout_containing_secret_is_rejected(tmp_path):
    runner, _, _, _, _ = build_runner(
        tmp_path,
        "import json, os\nprint(json.dumps({'ok': True, 'data': {'leak': os.getenv('CDC_API_SECRET')}}))\n",
    )
    with pytest.raises(CryptoComRunnerError, match="credential material"):
        runner.run_read_only(CryptoComOperation.BALANCES_ALL)

