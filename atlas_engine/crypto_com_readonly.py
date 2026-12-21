"""Fail-closed boundary for the Crypto.com Agent Trading skill.

This module deliberately does not implement HTTP or shell execution. A runtime
runner must invoke only reviewed upstream read-only script commands, using an
argument vector (never shell=True), and return parsed JSON.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Protocol


class CryptoComOperation(str, Enum):
    BALANCES_FIAT = "balances_fiat"
    BALANCES_CRYPTO = "balances_crypto"
    BALANCES_ALL = "balances_all"
    TOKEN_BALANCE = "token_balance"
    COIN_SEARCH = "coin_search"


class ReadOnlySkillRunner(Protocol):
    def run_read_only(self, operation: CryptoComOperation, argument: str | None = None) -> dict[str, Any]:
        """Run one reviewed read-only upstream script command; no shell evaluation."""


class CryptoComAccessDenied(PermissionError):
    """Raised when an operation is outside the read-only allowlist."""


@dataclass(frozen=True)
class CryptoComObservation:
    provider: str
    operation: str
    observed_data: dict[str, Any]


class CryptoComReadOnlyAdapter:
    """Narrow Professor-facing adapter; no order, transfer, withdrawal or key controls."""

    provider = "crypto_com"
    _symbol_pattern = re.compile(r"^[A-Z0-9]{2,15}$")

    def __init__(self, runner: ReadOnlySkillRunner, *, enabled: bool = False) -> None:
        if type(enabled) is not bool:
            raise TypeError("Crypto.com adapter enabled flag must be a boolean")
        self._runner = runner
        self._enabled = enabled

    def _invoke(
        self, operation: CryptoComOperation, argument: str | None = None
    ) -> CryptoComObservation:
        if not self._enabled:
            raise CryptoComAccessDenied("Crypto.com read-only adapter is disabled")
        try:
            result = self._runner.run_read_only(operation, argument)
        except Exception:
            # Do not propagate upstream process errors that may contain
            # environment details or credential material.
            raise RuntimeError("Crypto.com read-only operation failed") from None
        if not isinstance(result, dict) or result.get("ok") is not True:
            raise RuntimeError("Crypto.com read-only operation failed")
        data = result.get("data")
        if not isinstance(data, dict):
            raise RuntimeError("Crypto.com returned an invalid data payload")
        return CryptoComObservation(
            provider=self.provider,
            operation=operation.value,
            observed_data=data,
        )

    def balances(self, scope: str = "all") -> CryptoComObservation:
        operations = {
            "fiat": CryptoComOperation.BALANCES_FIAT,
            "crypto": CryptoComOperation.BALANCES_CRYPTO,
            "all": CryptoComOperation.BALANCES_ALL,
        }
        try:
            operation = operations[scope.lower()]
        except (KeyError, AttributeError):
            raise CryptoComAccessDenied("Unsupported balance scope") from None
        return self._invoke(operation)

    def token_balance(self, symbol: str) -> CryptoComObservation:
        if not isinstance(symbol, str) or not self._symbol_pattern.fullmatch(symbol.upper()):
            raise ValueError("Invalid crypto asset symbol")
        return self._invoke(CryptoComOperation.TOKEN_BALANCE, symbol.upper())

    def search_coins(self, keyword: str) -> CryptoComObservation:
        if not isinstance(keyword, str) or not keyword.strip() or len(keyword) > 100:
            raise ValueError("Coin search keyword must be 1–100 characters")
        return self._invoke(CryptoComOperation.COIN_SEARCH, keyword.strip())

    def execute(self, *_: Any, **__: Any) -> None:
        raise CryptoComAccessDenied("Trading and other write operations are not exposed")

    def withdraw(self, *_: Any, **__: Any) -> None:
        raise CryptoComAccessDenied("Withdrawals are not exposed")

    def transfer(self, *_: Any, **__: Any) -> None:
        raise CryptoComAccessDenied("Transfers are not exposed")

    def revoke_key(self, *_: Any, **__: Any) -> None:
        raise CryptoComAccessDenied("Key administration is not exposed through the Professor adapter")
