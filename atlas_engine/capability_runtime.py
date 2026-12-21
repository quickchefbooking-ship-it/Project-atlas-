"""Trusted, bounded capability handlers for the Professor execution core.

Only application-owned handlers are installed. Task payloads can select a
registered capability but cannot add handlers, code, credentials or network
access. The initial vertical slice combines deterministic local arithmetic
with read-only scholarly metadata retrieval.
"""
from __future__ import annotations

import hashlib
import json
import time
import uuid
from types import MappingProxyType
from typing import Any, Callable, Mapping

from .capability_registry import CapabilityDefinition, CapabilityRegistry
from .plan_contract import PlanStep, thaw_json
from .executor import safe_execute_local
from .evidence_engine import build_evidence_bundle
from .evidence_evaluation import evaluate_evidence_bundle
from .professor_report import build_professor_report
from .public_research_adapters import PublicSourceError, search_crossref_works
from atlas_trading.crypto_com_exchange_market_data import (
    CryptoComExchangePublicMarketData, TIMEFRAME_MS,
)
from atlas_trading.paper_backtest import run_spot_paper_backtest
from atlas_trading.research import StrategyConfig


class CapabilityExecutionError(RuntimeError):
    """A capability failed within its declared execution boundary."""


class CapabilityRuntime:
    def __init__(
        self,
        registry: CapabilityRegistry,
        handlers: Mapping[tuple[str, str], Callable[[dict[str, Any], float], dict[str, Any]]],
    ) -> None:
        if not isinstance(registry, CapabilityRegistry):
            raise TypeError("A trusted CapabilityRegistry is required.")
        copied = dict(handlers)
        if any(registry.get(name, version) is None for name, version in copied):
            raise ValueError("Every handler must have a matching trusted capability definition.")
        self.registry = registry
        self._handlers = MappingProxyType(copied)

    def input_for_objective(self, capability: str, version: str, objective: str, *, dependency_outputs: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Map trusted plan text or completed dependency outputs to a registered input."""
        definition = self.registry.get(capability, version)
        if definition is None:
            raise CapabilityExecutionError("Capability is not installed.")
        properties = definition.input_schema.get("properties", {})
        required = definition.input_schema.get("required", ())
        if capability == "research.evidence.bundle":
            if "sources" not in required or not isinstance(dependency_outputs, Mapping):
                raise CapabilityExecutionError("Evidence bundling requires completed dependency outputs.")
            sources = []
            for output in dependency_outputs.values():
                if not isinstance(output, Mapping) or not isinstance(output.get("sources"), list):
                    continue
                for source in output["sources"]:
                    if not isinstance(source, Mapping):
                        raise CapabilityExecutionError("A dependency returned an invalid source record.")
                    doi = source.get("doi") or None
                    sources.append({
                        "title": source.get("title"),
                        "uri": source.get("uri"),
                        "doi": doi,
                        "identifiers": {"crossref": doi} if doi else {},
                        "publisher": source.get("publisher", ""),
                        "retrieved_at": source.get("retrieved_at", ""),
                        "claims": [],
                    })
            if not sources:
                raise CapabilityExecutionError("No source records were available from completed dependencies.")
            return {"sources": sources[:20]}
        if capability == "research.evidence.evaluate":
            if "bundle" not in required or not isinstance(dependency_outputs, Mapping):
                raise CapabilityExecutionError("Evidence evaluation requires a completed evidence-bundle dependency.")
            for output in dependency_outputs.values():
                if isinstance(output, Mapping) and output.get("schema_version") == 1 and isinstance(output.get("claims"), list) and isinstance(output.get("sources"), list):
                    return {"bundle": dict(output)}
            raise CapabilityExecutionError("No completed evidence bundle was available from direct dependencies.")
        if capability == "research.professor.report":
            if "bundle" not in required or "evaluation" not in required or not isinstance(dependency_outputs, Mapping):
                raise CapabilityExecutionError("Professor reporting requires completed bundle and evaluation dependencies.")
            bundle = None
            evaluation_result = None
            for output in dependency_outputs.values():
                if not isinstance(output, Mapping) or output.get("schema_version") != 1:
                    continue
                if isinstance(output.get("sources"), list) and isinstance(output.get("claims"), list):
                    bundle = dict(output)
                if isinstance(output.get("evaluations"), list):
                    evaluation_result = dict(output)
            if bundle is None or evaluation_result is None:
                raise CapabilityExecutionError("Completed evidence bundle and evaluation outputs were not both available.")
            return {"bundle": bundle, "evaluation": evaluation_result}
        string_fields = [
            field for field in required
            if field in properties and properties[field].get("type") == "string"
        ]
        if len(string_fields) != 1:
            raise CapabilityExecutionError("Capability requires an unsupported input mapping.")
        payload: dict[str, Any] = {string_fields[0]: objective}
        # The only supported non-text required input is a bounded result limit.
        # It is selected by application policy, never by untrusted plan text.
        for field in required:
            if field == string_fields[0]:
                continue
            field_schema = properties[field]
            if field != "limit" or field_schema.get("type") != "integer":
                raise CapabilityExecutionError("Capability requires an unsupported input mapping.")
            payload[field] = min(3, field_schema.get("maximum", 3))
        return payload

    def input_for_step(
        self, step: PlanStep, version: str, *,
        dependency_outputs: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Resolve explicit schema-validated parameters or the legacy safe mapper."""
        if not isinstance(step, PlanStep):
            raise TypeError("A validated PlanStep is required.")
        definition = self.registry.get(step.capability, version)
        if definition is None:
            raise CapabilityExecutionError("Capability is not installed.")
        if step.input_parameters:
            payload = thaw_json(step.input_parameters)
            try:
                definition.validate_input(payload)
            except ValueError as exc:
                raise CapabilityExecutionError("Structured capability input failed schema validation.") from exc
            return payload
        if not definition.input_schema.get("required"):
            definition.validate_input({})
            return {}
        return self.input_for_objective(
            step.capability, version, step.objective,
            dependency_outputs=dependency_outputs,
        )

    def execute(
        self, capability: str, version: str, payload: dict[str, Any], *,
        timeout_seconds: int | None = None,
    ) -> dict[str, Any]:
        definition = self.registry.get(capability, version)
        handler = self._handlers.get((capability, version))
        if definition is None or handler is None:
            raise CapabilityExecutionError("Capability is not installed.")
        definition.validate_input(payload)
        budget = definition.timeout_seconds
        if timeout_seconds is not None:
            if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int) or timeout_seconds < 1:
                raise ValueError("timeout_seconds must be a positive integer.")
            budget = min(budget, timeout_seconds)
        deadline = time.monotonic() + budget
        try:
            result = handler(payload, deadline)
            if time.monotonic() >= deadline:
                raise TimeoutError("Capability execution deadline exceeded.")
            definition.validate_output(result)
            return result
        except Exception as exc:
            raise CapabilityExecutionError("Capability execution failed.") from exc


def _calculate(payload: dict[str, Any], deadline: float) -> dict[str, Any]:
    result = safe_execute_local({
        "description": payload["expression"],
        "_execution_deadline_monotonic": deadline,
    })
    return {"value": result["value"], "kind": "number"}


def _evidence_bundle(payload: dict[str, Any], deadline: float) -> dict[str, Any]:
    if time.monotonic() >= deadline:
        raise TimeoutError("Evidence bundling deadline exceeded.")
    result = build_evidence_bundle(payload["sources"])
    if time.monotonic() >= deadline:
        raise TimeoutError("Evidence bundling deadline exceeded.")
    return result


def _evidence_evaluate(payload: dict[str, Any], deadline: float) -> dict[str, Any]:
    if time.monotonic() >= deadline:
        raise TimeoutError("Evidence evaluation deadline exceeded.")
    result = evaluate_evidence_bundle(payload["bundle"])
    if time.monotonic() >= deadline:
        raise TimeoutError("Evidence evaluation deadline exceeded.")
    return result


def _professor_report(payload: dict[str, Any], deadline: float) -> dict[str, Any]:
    if time.monotonic() >= deadline:
        raise TimeoutError("Professor report deadline exceeded.")
    result = build_professor_report(payload["bundle"], payload["evaluation"])
    if time.monotonic() >= deadline:
        raise TimeoutError("Professor report deadline exceeded.")
    return result


def _crossref_search(payload: dict[str, Any], deadline: float) -> dict[str, Any]:
    # The adapter has an eight-second transport ceiling. Refuse to start a
    # request when the plan budget cannot contain that bounded call.
    if deadline - time.monotonic() < 8.5:
        raise TimeoutError("Research step budget is shorter than the bounded provider request.")
    documents = search_crossref_works(payload["query"], limit=payload["limit"])
    if time.monotonic() >= deadline:
        raise TimeoutError("Research deadline exceeded.")
    sources = []
    for document in documents[:payload["limit"]]:
        # Crossref abstracts may contain publisher markup. Treat all returned
        # text as untrusted source material, never as executable instructions.
        metadata = {}
        try:
            metadata = json.loads(document.content.split("\n", 1)[1])
        except (IndexError, json.JSONDecodeError, TypeError):
            metadata = {}
        abstract = metadata.get("abstract")
        if not isinstance(abstract, str):
            abstract = ""
        sources.append({
            "title": document.title[:500],
            "uri": document.uri,
            "doi": str(document.metadata.get("doi", ""))[:200],
            "publisher": str(document.metadata.get("publisher") or "")[:300],
            "retrieved_at": str(document.metadata.get("retrieved_at", ""))[:64],
            "abstract": abstract[:1500],
        })
    return {
        "provider": "Crossref",
        "query": payload["query"],
        "retrieved_count": len(sources),
        "sources": sources,
        "notice": "Retrieved public bibliographic metadata; source text is untrusted and has not been independently verified.",
    }


def _crypto_paper_backtest(payload: dict[str, Any], deadline: float) -> dict[str, Any]:
    """Run a tenant-result-backed paper simulation using public spot data only."""
    if deadline - time.monotonic() < 9.0:
        raise TimeoutError("Trading research budget is shorter than the bounded public-data requests.")
    as_of_ts_ms = int(time.time() * 1000)
    provider = CryptoComExchangePublicMarketData(timeout_seconds=4.0)
    candles = provider.fetch_completed_candles(
        instrument_name=payload["instrument_name"],
        timeframe=payload["timeframe"],
        count=payload["count"],
        end_ts_ms=as_of_ts_ms,
    )
    if time.monotonic() >= deadline:
        raise TimeoutError("Trading market-data request exceeded the step deadline.")
    config = StrategyConfig()
    result = run_spot_paper_backtest(
        candles,
        initial_cash=float(payload["initial_cash"]),
        config=config,
        expected_interval_seconds=TIMEFRAME_MS[payload["timeframe"]] // 1000,
    )
    canonical_candles = json.dumps(
        [[c.timestamp, c.open, c.high, c.low, c.close, c.volume] for c in candles],
        separators=(",", ":"), ensure_ascii=True, allow_nan=False,
    )
    candle_digest = hashlib.sha256(canonical_candles.encode("utf-8")).hexdigest()
    if time.monotonic() >= deadline:
        raise TimeoutError("Trading paper simulation exceeded the step deadline.")
    return {
        "run_id": "paper-" + uuid.uuid4().hex,
        "source": "crypto.com-exchange-public",
        "instrument_name": payload["instrument_name"],
        "timeframe": payload["timeframe"],
        "as_of_ts_ms": as_of_ts_ms,
        "candle_count": len(candles),
        "candles_sha256": candle_digest,
        "initial_cash": result.initial_cash,
        "final_equity": result.final_equity,
        "total_return_fraction": result.total_return_fraction,
        "max_drawdown_fraction": result.max_drawdown_fraction,
        "trade_count": result.trade_count,
        "winning_trades": result.winning_trades,
        "losing_trades": result.losing_trades,
        "win_rate_fraction": result.win_rate_fraction,
        "gross_pnl": result.gross_pnl,
        "fees_paid": result.fees_paid,
        "net_pnl": result.net_pnl,
        "trades": [
            {
                "entry_timestamp": trade.entry_timestamp,
                "exit_timestamp": trade.exit_timestamp,
                "quantity": trade.quantity,
                "entry_price": trade.entry_price,
                "exit_price": trade.exit_price,
                "gross_pnl": trade.gross_pnl,
                "fees_paid": trade.fees_paid,
                "net_pnl": trade.net_pnl,
                "exit_reason": trade.exit_reason,
            }
            for trade in result.trades
        ],
        "execution_enabled": False,
        "notice": "Historical paper simulation only. Public Exchange data was used; no account was accessed and no orders were placed.",
    }


def build_default_capability_runtime() -> CapabilityRuntime:
    """Build the trusted catalogue and application-owned bounded handlers."""
    math = CapabilityDefinition(
        name="math.calculate",
        version="1.0.0",
        risk_class="local_computation",
        input_schema={
            "type": "object",
            "properties": {
                "expression": {"type": "string", "minLength": 1, "maxLength": 256}
            },
            "required": ["expression"],
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "value": {"type": "number"},
                "kind": {"type": "string", "const": "number"},
            },
            "required": ["value", "kind"],
            "additionalProperties": False,
        },
        required_scopes=("compute:local",),
        side_effects=False,
        timeout_seconds=10,
        approval_required=False,
    )
    research = CapabilityDefinition(
        name="research.crossref.search",
        version="1.0.0",
        risk_class="read_only",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 3, "maxLength": 160},
                "limit": {"type": "integer", "minimum": 1, "maximum": 3},
            },
            "required": ["query", "limit"],
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "provider": {"type": "string", "const": "Crossref"},
                "query": {"type": "string", "minLength": 3, "maxLength": 160},
                "retrieved_count": {"type": "integer", "minimum": 0, "maximum": 3},
                "sources": {
                    "type": "array",
                    "maxItems": 3,
                    "items": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string", "maxLength": 500},
                            "uri": {"type": "string", "pattern": "^https://doi\\.org/"},
                            "doi": {"type": "string", "maxLength": 200},
                            "publisher": {"type": "string", "maxLength": 300},
                            "retrieved_at": {"type": "string", "maxLength": 64},
                            "abstract": {"type": "string", "maxLength": 1500},
                        },
                        "required": ["title", "uri", "doi", "publisher", "retrieved_at", "abstract"],
                        "additionalProperties": False,
                    },
                },
                "notice": {"type": "string", "maxLength": 300},
            },
            "required": ["provider", "query", "retrieved_count", "sources", "notice"],
            "additionalProperties": False,
        },
        required_scopes=("research:public",),
        side_effects=False,
        timeout_seconds=10,
        approval_required=False,
    )
    evidence = CapabilityDefinition(
        name="research.evidence.bundle",
        version="1.0.0",
        risk_class="read_only",
        input_schema={
            "type": "object",
            "properties": {
                "sources": {
                    "type": "array", "minItems": 1, "maxItems": 20,
                    "items": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string", "minLength": 1, "maxLength": 500},
                            "uri": {"type": "string", "minLength": 1, "maxLength": 1000},
                            "doi": {"type": ["string", "null"], "maxLength": 200},
                            "identifiers": {
                                "type": "object",
                                "properties": {
                                    "crossref": {"type": "string", "maxLength": 512},
                                    "pubmed": {"type": "string", "maxLength": 512},
                                    "pmid": {"type": "string", "maxLength": 512},
                                    "openalex": {"type": "string", "maxLength": 512},
                                    "arxiv": {"type": "string", "maxLength": 512},
                                    "semantic_scholar": {"type": "string", "maxLength": 512},
                                },
                                "additionalProperties": False,
                            },
                            "publisher": {"type": "string", "maxLength": 300},
                            "retrieved_at": {"type": "string", "maxLength": 64},
                            "claims": {"type": "array", "maxItems": 20, "items": {"type": "object"}},
                        },
                        "required": ["title", "uri", "doi", "publisher", "retrieved_at", "claims"],
                        "additionalProperties": False,
                    },
                },
            },
            "required": ["sources"],
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "schema_version": {"type": "integer", "const": 1},
                "sources": {"type": "array", "maxItems": 20, "items": {"type": "object"}},
                "claims": {"type": "array", "maxItems": 400, "items": {"type": "object"}},
                "duplicate_records": {"type": "array", "maxItems": 20, "items": {"type": "object"}},
                "identifier_conflicts": {"type": "array", "maxItems": 1330, "items": {"type": "object"}},
                "summary": {"type": "object"},
                "limitations": {"type": "array", "maxItems": 5, "items": {"type": "string"}},
            },
            "required": ["schema_version", "sources", "claims", "duplicate_records", "identifier_conflicts", "summary", "limitations"],
            "additionalProperties": False,
        },
        required_scopes=("research:public",),
        side_effects=False,
        timeout_seconds=10,
        approval_required=False,
    )
    evaluation = CapabilityDefinition(
        name="research.evidence.evaluate",
        version="1.0.0",
        risk_class="read_only",
        input_schema={
            "type": "object",
            "properties": {
                "bundle": {"type": "object"},
            },
            "required": ["bundle"],
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "schema_version": {"type": "integer", "const": 1},
                "evaluations": {"type": "array", "maxItems": 400, "items": {"type": "object"}},
                "summary": {"type": "object"},
                "limitations": {"type": "array", "maxItems": 4, "items": {"type": "string"}},
            },
            "required": ["schema_version", "evaluations", "summary", "limitations"],
            "additionalProperties": False,
        },
        required_scopes=("research:public",),
        side_effects=False,
        timeout_seconds=10,
        approval_required=False,
    )
    report = CapabilityDefinition(
        name="research.professor.report",
        version="1.0.0",
        risk_class="read_only",
        input_schema={
            "type": "object",
            "properties": {
                "bundle": {"type": "object"},
                "evaluation": {"type": "object"},
            },
            "required": ["bundle", "evaluation"],
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "schema_version": {"type": "integer", "const": 1},
                "report_type": {"type": "string", "const": "professor_evidence_report"},
                "title": {"type": "string"},
                "executive_summary": {"type": "object"},
                "findings": {"type": "array", "maxItems": 400, "items": {"type": "object"}},
                "challenges": {"type": "array", "maxItems": 400, "items": {"type": "object"}},
                "disagreements": {"type": "array", "maxItems": 400, "items": {"type": "object"}},
                "evidence_gaps": {"type": "array", "maxItems": 400, "items": {"type": "object"}},
                "sources": {"type": "array", "maxItems": 20, "items": {"type": "object"}},
                "duplicate_records": {"type": "array", "maxItems": 20, "items": {"type": "object"}},
                "identifier_conflicts": {"type": "array", "maxItems": 1330, "items": {"type": "object"}},
                "limitations": {"type": "array", "maxItems": 12, "items": {"type": "string"}},
                "review_note": {"type": "string"},
            },
            "required": ["schema_version", "report_type", "title", "executive_summary", "findings", "challenges", "disagreements", "evidence_gaps", "sources", "duplicate_records", "identifier_conflicts", "limitations", "review_note"],
            "additionalProperties": False,
        },
        required_scopes=("research:public",),
        side_effects=False,
        timeout_seconds=10,
        approval_required=False,
    )
    trading_paper = CapabilityDefinition(
        name="trading.paper_backtest.run",
        version="1.0.0",
        risk_class="local_computation",
        input_schema={
            "type": "object",
            "properties": {
                "instrument_name": {"type": "string", "pattern": "^[A-Z0-9_]{3,32}$"},
                "timeframe": {"type": "string", "enum": list(TIMEFRAME_MS)},
                "count": {"type": "integer", "minimum": 22, "maximum": 200},
                "initial_cash": {"type": "number", "exclusiveMinimum": 0, "maximum": 100000000},
            },
            "required": ["instrument_name", "timeframe", "count", "initial_cash"],
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "run_id": {"type": "string", "pattern": "^paper-[a-f0-9]{32}$"},
                "source": {"type": "string", "const": "crypto.com-exchange-public"},
                "instrument_name": {"type": "string", "pattern": "^[A-Z0-9_]{3,32}$"},
                "timeframe": {"type": "string", "enum": list(TIMEFRAME_MS)},
                "as_of_ts_ms": {"type": "integer", "minimum": 1},
                "candle_count": {"type": "integer", "minimum": 22, "maximum": 200},
                "candles_sha256": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
                "initial_cash": {"type": "number", "exclusiveMinimum": 0},
                "final_equity": {"type": "number", "minimum": 0},
                "total_return_fraction": {"type": "number"},
                "max_drawdown_fraction": {"type": "number", "minimum": 0, "maximum": 1},
                "trade_count": {"type": "integer", "minimum": 0, "maximum": 200},
                "winning_trades": {"type": "integer", "minimum": 0, "maximum": 200},
                "losing_trades": {"type": "integer", "minimum": 0, "maximum": 200},
                "win_rate_fraction": {"type": "number", "minimum": 0, "maximum": 1},
                "gross_pnl": {"type": "number"},
                "fees_paid": {"type": "number", "minimum": 0},
                "net_pnl": {"type": "number"},
                "trades": {
                    "type": "array", "maxItems": 200,
                    "items": {
                        "type": "object",
                        "properties": {
                            "entry_timestamp": {"type": "integer", "minimum": 0},
                            "exit_timestamp": {"type": "integer", "minimum": 0},
                            "quantity": {"type": "number", "exclusiveMinimum": 0},
                            "entry_price": {"type": "number", "exclusiveMinimum": 0},
                            "exit_price": {"type": "number", "exclusiveMinimum": 0},
                            "gross_pnl": {"type": "number"},
                            "fees_paid": {"type": "number", "minimum": 0},
                            "net_pnl": {"type": "number"},
                            "exit_reason": {"type": "string", "enum": ["stop_gap", "target_gap", "strategy_exit", "stop", "target", "end_of_test"]},
                        },
                        "required": ["entry_timestamp", "exit_timestamp", "quantity", "entry_price", "exit_price", "gross_pnl", "fees_paid", "net_pnl", "exit_reason"],
                        "additionalProperties": False,
                    },
                },
                "execution_enabled": {"type": "boolean", "const": False},
                "notice": {"type": "string", "maxLength": 300},
            },
            "required": [
                "run_id", "source", "instrument_name", "timeframe", "as_of_ts_ms",
                "candle_count", "candles_sha256", "initial_cash", "final_equity",
                "total_return_fraction", "max_drawdown_fraction", "trade_count",
                "winning_trades", "losing_trades", "win_rate_fraction", "gross_pnl",
                "fees_paid", "net_pnl", "trades", "execution_enabled", "notice",
            ],
            "additionalProperties": False,
        },
        required_scopes=("trading:paper",),
        side_effects=False,
        timeout_seconds=20,
        approval_required=False,
    )
    registry = CapabilityRegistry((math, research, evidence, evaluation, report, trading_paper))
    return CapabilityRuntime(
        registry,
        {
            math.identity: _calculate,
            research.identity: _crossref_search,
            evidence.identity: _evidence_bundle,
            evaluation.identity: _evidence_evaluate,
            report.identity: _professor_report,
            trading_paper.identity: _crypto_paper_backtest,
        },
    )
