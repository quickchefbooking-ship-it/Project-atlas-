"""Read-only preflight for a supervised Professor paper strategy request.

This capability deliberately does not fetch candles, run a simulation, or write
to the legacy unscoped paper ledger. It verifies an independently approved
tenant-owned candidate and stops where the current strategy schemas diverge.
"""
from __future__ import annotations

import re
import sqlite3
import time
from typing import Any, Mapping

from .capability_registry import CapabilityDefinition
from .identity_policy import RequestPrincipal, authorize_tenant_resource
from .professor_paper_strategy_adapter import (
    PAPER_TIMEFRAMES,
    ProfessorPaperStrategyAdapter,
)
from .professor_strategy_review import TenantStrategyReviewRepository


PAPER_PREFLIGHT_CAPABILITY = "trading.paper_backtest.preflight"
PAPER_PREFLIGHT_VERSION = "1.0.0"
_SPOT_INSTRUMENT_PATTERN = r"^[A-Z0-9]{2,20}_[A-Z0-9]{2,20}$"
_INSTRUMENT_RE = re.compile(_SPOT_INSTRUMENT_PATTERN)

MISSING_STRATEGY_MAPPING = (
    "adaptive_regime_v1 has no behavior-preserving mapping to the runner's EMA/ATR StrategyConfig",
    "approved candidate does not define ATR period or ATR stop multiple",
    "approved candidate does not define reward target, position risk, or allocation bounds",
    "runner applies a fixed EMA-crossover strategy rather than the candidate's regime and momentum rules",
)


def build_paper_preflight_definition() -> CapabilityDefinition:
    """Return the versioned, read-only capability contract."""
    return CapabilityDefinition(
        name=PAPER_PREFLIGHT_CAPABILITY,
        version=PAPER_PREFLIGHT_VERSION,
        risk_class="read_only",
        input_schema={
            "type": "object",
            "properties": {
                "candidate_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "instrument_name": {
                    "type": "string",
                    "minLength": 5,
                    "maxLength": 41,
                    "pattern": _SPOT_INSTRUMENT_PATTERN,
                },
                "timeframe": {
                    "type": "string",
                    "enum": sorted(PAPER_TIMEFRAMES),
                },
                "candle_count": {"type": "integer", "minimum": 22, "maximum": 500},
                "starting_cash": {
                    "type": "number",
                    "exclusiveMinimum": 0,
                    "maximum": 100_000_000,
                },
            },
            "required": [
                "candidate_id", "instrument_name", "timeframe",
                "candle_count", "starting_cash",
            ],
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "schema_version": {"type": "integer", "const": 1},
                "status": {"type": "string", "const": "blocked"},
                "mode": {"type": "string", "const": "supervised_paper_preflight"},
                "reason_code": {
                    "type": "string",
                    "const": "strategy_mapping_unavailable",
                },
                "candidate_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "candidate_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                "strategy_family": {"type": "string", "minLength": 1, "maxLength": 64},
                "instrument_name": {"type": "string", "pattern": _SPOT_INSTRUMENT_PATTERN},
                "instrument_verification": {"type": "string", "const": "not_checked"},
                "timeframe": {"type": "string", "enum": sorted(PAPER_TIMEFRAMES)},
                "candle_count": {"type": "integer", "minimum": 22, "maximum": 500},
                "starting_cash": {"type": "number", "exclusiveMinimum": 0},
                "candidate_approved": {"type": "boolean", "const": True},
                "missing_mapping": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": 8,
                    "items": {"type": "string", "minLength": 1, "maxLength": 240},
                },
                "market_data_requested": {"type": "boolean", "const": False},
                "simulation_started": {"type": "boolean", "const": False},
                "ledger_written": {"type": "boolean", "const": False},
                "paper_only": {"type": "boolean", "const": True},
                "execution_enabled": {"type": "boolean", "const": False},
                "notice": {"type": "string", "minLength": 1, "maxLength": 500},
            },
            "required": [
                "schema_version", "status", "mode", "reason_code",
                "candidate_id", "candidate_sha256", "strategy_family",
                "instrument_name", "instrument_verification", "timeframe",
                "candle_count", "starting_cash", "candidate_approved",
                "missing_mapping", "market_data_requested",
                "simulation_started", "ledger_written", "paper_only",
                "execution_enabled", "notice",
            ],
            "additionalProperties": False,
        },
        required_scopes=("strategies:read", "trading:paper"),
        side_effects=False,
        timeout_seconds=5,
        approval_required=False,
        requires_structured_input=True,
    )


def paper_strategy_preflight(
    payload: dict[str, Any],
    deadline: float,
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """Check a private approved candidate and report why no run can start."""
    if time.monotonic() >= deadline:
        raise TimeoutError("Paper strategy preflight deadline exceeded.")
    principal = context.get("principal")
    connection = context.get("connection")
    if not isinstance(principal, RequestPrincipal):
        raise PermissionError("A verified request principal is required.")
    authorize_tenant_resource(
        principal,
        principal.tenant_id,
        {"strategies:read", "trading:paper"},
    )
    if not isinstance(connection, sqlite3.Connection):
        raise RuntimeError("Tenant strategy review storage is unavailable.")
    if not _INSTRUMENT_RE.fullmatch(payload["instrument_name"]):
        raise ValueError("Only bounded spot-pair instrument syntax is accepted.")

    repository = TenantStrategyReviewRepository(connection, principal)
    approved = ProfessorPaperStrategyAdapter(repository).prepare(payload["candidate_id"])
    if "crypto" not in approved.paper_asset_classes:
        raise ValueError("The approved candidate is not scoped to spot crypto.")
    if payload["timeframe"] not in approved.timeframes:
        raise ValueError("The requested timeframe is not covered by the approved candidate.")
    if time.monotonic() >= deadline:
        raise TimeoutError("Paper strategy preflight deadline exceeded.")

    return {
        "schema_version": 1,
        "status": "blocked",
        "mode": "supervised_paper_preflight",
        "reason_code": "strategy_mapping_unavailable",
        "candidate_id": approved.candidate_id,
        "candidate_sha256": approved.candidate_sha256,
        "strategy_family": approved.strategy_family,
        "instrument_name": payload["instrument_name"],
        "instrument_verification": "not_checked",
        "timeframe": payload["timeframe"],
        "candle_count": payload["candle_count"],
        "starting_cash": payload["starting_cash"],
        "candidate_approved": True,
        "missing_mapping": list(MISSING_STRATEGY_MAPPING),
        "market_data_requested": False,
        "simulation_started": False,
        "ledger_written": False,
        "paper_only": True,
        "execution_enabled": False,
        "notice": (
            "No paper simulation was run. The approved Professor strategy cannot "
            "be mapped safely to the existing EMA/ATR runner without inventing "
            "strategy and risk parameters."
        ),
    }
