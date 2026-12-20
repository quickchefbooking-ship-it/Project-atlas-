"""Concrete, fail-closed subprocess runner for the reviewed Crypto.com skill.

The runner intentionally requires an operator-supplied immutable file-hash
manifest and a secret-store implementation. It never uses a shell, npx, a
caller-provided command, or a caller-provided script path.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Mapping, Protocol

try:
    from .crypto_com_readonly import CryptoComOperation, CryptoComAccessDenied
except ImportError:  # direct-file loading for isolated tests
    from crypto_com_readonly import CryptoComOperation, CryptoComAccessDenied


PINNED_UPSTREAM_COMMIT = "92e80c5527312d0acdf769f16511ba3c6db1f2fe"
_REQUIRED_FILES = (
    "scripts/account.ts",
    "scripts/coins.ts",
)
_TOKEN_RE = re.compile(r"^[A-Z0-9]{2,15}$")
_MAX_OUTPUT_BYTES = 256 * 1024
_MAX_STDERR_BYTES = 16 * 1024
_MAX_RUNTIME_SECONDS = 20.0


class SecretStore(Protocol):
    def get_secret(self, name: str) -> str:
        """Return a secret from the host's secret manager; never from source."""


class CryptoComRunnerConfigurationError(RuntimeError):
    pass


class CryptoComRunnerError(RuntimeError):
    pass


class CryptoComSubprocessRunner:
    """Execute only reviewed GET-backed skill script forms."""

    def __init__(
        self,
        *,
        skill_root: str | os.PathLike[str],
        tsx_executable: str | os.PathLike[str],
        secret_store: SecretStore,
        upstream_commit: str,
        file_sha256: Mapping[str, str],
        timeout_seconds: float = _MAX_RUNTIME_SECONDS,
        max_output_bytes: int = _MAX_OUTPUT_BYTES,
        max_stderr_bytes: int = _MAX_STDERR_BYTES,
    ) -> None:
        self._root = Path(skill_root).resolve(strict=True)
        self._tsx = Path(tsx_executable).resolve(strict=True)
        if not self._root.is_dir() or not self._tsx.is_file():
            raise CryptoComRunnerConfigurationError("Skill root and TypeScript runner must be valid paths")
        if upstream_commit != PINNED_UPSTREAM_COMMIT:
            raise CryptoComRunnerConfigurationError("Unreviewed Crypto.com upstream revision")
        if not isinstance(file_sha256, Mapping) or set(file_sha256) != set(_REQUIRED_FILES):
            raise CryptoComRunnerConfigurationError("A complete reviewed source hash manifest is required")
        for rel, digest in file_sha256.items():
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise CryptoComRunnerConfigurationError("Invalid source hash manifest")
            path = (self._root / rel).resolve(strict=True)
            if self._root not in path.parents or not path.is_file():
                raise CryptoComRunnerConfigurationError("Reviewed skill file is missing or outside skill root")
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise CryptoComRunnerConfigurationError("Installed Crypto.com skill source does not match reviewed hashes")
        if not (0 < timeout_seconds <= _MAX_RUNTIME_SECONDS):
            raise CryptoComRunnerConfigurationError("Runner timeout exceeds the security limit")
        if not (1024 <= max_output_bytes <= _MAX_OUTPUT_BYTES):
            raise CryptoComRunnerConfigurationError("Output limit exceeds the security limit")
        if not (1024 <= max_stderr_bytes <= _MAX_STDERR_BYTES):
            raise CryptoComRunnerConfigurationError("Error-output limit exceeds the security limit")
        self._secrets = secret_store
        self._timeout = timeout_seconds
        self._max_out = max_output_bytes
        self._max_err = max_stderr_bytes

    def _command(self, operation: CryptoComOperation, argument: str | None) -> list[str]:
        account = str(self._root / "scripts" / "account.ts")
        coins = str(self._root / "scripts" / "coins.ts")
        if operation is CryptoComOperation.BALANCES_FIAT:
            return [str(self._tsx), account, "balances", "fiat"]
        if operation is CryptoComOperation.BALANCES_CRYPTO:
            return [str(self._tsx), account, "balances", "crypto"]
        if operation is CryptoComOperation.BALANCES_ALL:
            return [str(self._tsx), account, "balances", "all"]
        if operation is CryptoComOperation.TOKEN_BALANCE:
            if not isinstance(argument, str) or not _TOKEN_RE.fullmatch(argument):
                raise ValueError("Invalid token symbol")
            return [str(self._tsx), account, "balance", argument]
        if operation is CryptoComOperation.COIN_SEARCH:
            if not isinstance(argument, str) or not argument.strip() or len(argument) > 100:
                raise ValueError("Invalid coin search keyword")
            payload = {
                "keyword": argument.strip(),
                "sort_by": "rank",
                "sort_direction": "asc",
                "native_currency": "USD",
                "page_size": 10,
            }
            return [str(self._tsx), coins, "search", json.dumps(payload, separators=(",", ":"), ensure_ascii=True)]
        raise CryptoComAccessDenied("Crypto.com operation is not allowlisted")

    @staticmethod
    def _minimal_environment(api_key: str, api_secret: str) -> dict[str, str]:
        env = {}
        for name in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME"):
            value = os.environ.get(name)
            if value:
                env[name] = value
        env.update({"CDC_API_KEY": api_key, "CDC_API_SECRET": api_secret, "CI": "1"})
        return env

    def run_read_only(self, operation: CryptoComOperation, argument: str | None = None) -> dict[str, Any]:
        if not isinstance(operation, CryptoComOperation):
            raise CryptoComAccessDenied("Crypto.com operation is not allowlisted")
        argv = self._command(operation, argument)  # validate before reading credentials or spawning
        try:
            api_key = self._secrets.get_secret("CDC_API_KEY")
            api_secret = self._secrets.get_secret("CDC_API_SECRET")
        except Exception:
            raise CryptoComRunnerError("Crypto.com credentials are unavailable in the secure secret store") from None
        if not isinstance(api_key, str) or not api_key or not isinstance(api_secret, str) or not api_secret:
            raise CryptoComRunnerError("Crypto.com credentials are unavailable in the secure secret store")

        started = time.monotonic()
        with tempfile.TemporaryFile() as stdout_file, tempfile.TemporaryFile() as stderr_file:
            try:
                process = subprocess.Popen(
                    argv,
                    cwd=str(self._root),
                    env=self._minimal_environment(api_key, api_secret),
                    stdin=subprocess.DEVNULL,
                    stdout=stdout_file,
                    stderr=stderr_file,
                    shell=False,
                    close_fds=True,
                )
            except Exception:
                raise CryptoComRunnerError("Crypto.com read-only process could not be started") from None

            while process.poll() is None:
                if time.monotonic() - started > self._timeout:
                    process.kill()
                    process.wait()
                    raise CryptoComRunnerError("Crypto.com read-only process timed out")
                if stdout_file.tell() > self._max_out or stderr_file.tell() > self._max_err:
                    process.kill()
                    process.wait()
                    raise CryptoComRunnerError("Crypto.com read-only process exceeded output limits")
                time.sleep(0.025)

            if stdout_file.tell() > self._max_out or stderr_file.tell() > self._max_err:
                raise CryptoComRunnerError("Crypto.com read-only process exceeded output limits")
            if process.returncode != 0:
                raise CryptoComRunnerError("Crypto.com read-only process returned an error")
            stdout_file.seek(0)
            raw = stdout_file.read(self._max_out + 1)

        try:
            decoded = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise CryptoComRunnerError("Crypto.com returned invalid JSON") from None
        if api_key in decoded or api_secret in decoded:
            raise CryptoComRunnerError("Crypto.com response contained credential material")
        try:
            result = json.loads(decoded)
        except json.JSONDecodeError:
            raise CryptoComRunnerError("Crypto.com returned invalid JSON") from None
        if not isinstance(result, dict) or result.get("ok") is not True or not isinstance(result.get("data"), dict):
            raise CryptoComRunnerError("Crypto.com returned an invalid response envelope")
        return result
