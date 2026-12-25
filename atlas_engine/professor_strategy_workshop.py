"""Professor-owned strategy research: propose validated, non-executable candidates.

The trading arm is a consumer of Professor-approved strategy artifacts, not an
independent reasoning engine. This module sends research through the existing
Professor cognitive pipeline and returns a bounded proposal for later evaluation
and independent review. It never emits executable code or submits orders.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from .cognitive_kernel import CognitiveRequest
from .conversation_service import ConversationNotConfigured, ConversationService

MAX_CANDIDATE_JSON_CHARS = 8_000
MAX_TEXT_CHARS = 600
MAX_ITEMS = 8
ASSET_CLASSES = frozenset({
    "crypto", "equities", "forex", "commodities", "indices",
})
TIMEFRAMES = frozenset({"5m", "15m", "1h", "4h", "1d"})
_STRATEGY_SPECIFICATION_FIELDS = frozenset({
    "family", "fast_window", "slow_window", "momentum_window",
    "trend_threshold_bps", "momentum_threshold_bps",
    "high_volatility_threshold_bps", "direction", "signal_timing",
})
_REQUIRED_FIELDS = frozenset({
    "name", "hypothesis", "market_scope", "timeframes", "strategy_specification",
    "entry_hypotheses", "exit_hypotheses", "risk_controls",
    "evaluation_plan", "failure_modes", "data_requirements", "assumptions", "evidence_citations",
})
_FORBIDDEN_MARKERS = re.compile(
    r"\b(api[_ -]?key|secret|password|private key|broker credential|"
    r"live order|place order|execute trade|production deployment)\b",
    re.IGNORECASE,
)


class StrategyResearchError(ValueError):
    """Professor could not produce a safe, valid strategy research candidate."""


@dataclass(frozen=True)
class AdaptiveStrategySpecification:
    """Bounded parameters for the fixed, allowlisted adaptive regime engine."""

    family: str = "adaptive_regime_v1"
    fast_window: int = 3
    slow_window: int = 8
    momentum_window: int = 5
    trend_threshold_bps: int = 50
    momentum_threshold_bps: int = 20
    high_volatility_threshold_bps: int = 400
    direction: str = "long_only"
    signal_timing: str = "next_completed_bar_open"

    def __post_init__(self) -> None:
        if self.family != "adaptive_regime_v1":
            raise ValueError("family must be adaptive_regime_v1")
        bounds = {
            "fast_window": (2, 50),
            "slow_window": (3, 200),
            "momentum_window": (1, 100),
            "trend_threshold_bps": (1, 500),
            "momentum_threshold_bps": (1, 500),
            "high_volatility_threshold_bps": (10, 2000),
        }
        for field_name, (minimum, maximum) in bounds.items():
            value = getattr(self, field_name)
            if type(value) is not int or not minimum <= value <= maximum:
                raise ValueError(f"{field_name} must be an integer from {minimum} to {maximum}")
        if self.fast_window >= self.slow_window:
            raise ValueError("fast_window must be smaller than slow_window")
        if self.direction != "long_only":
            raise ValueError("direction must be long_only")
        if self.signal_timing != "next_completed_bar_open":
            raise ValueError("signal_timing must be next_completed_bar_open")

    def to_record(self) -> dict[str, Any]:
        return {
            "family": self.family,
            "fast_window": self.fast_window,
            "slow_window": self.slow_window,
            "momentum_window": self.momentum_window,
            "trend_threshold_bps": self.trend_threshold_bps,
            "momentum_threshold_bps": self.momentum_threshold_bps,
            "high_volatility_threshold_bps": self.high_volatility_threshold_bps,
            "direction": self.direction,
            "signal_timing": self.signal_timing,
        }


def _parse_strategy_specification(value: Any) -> AdaptiveStrategySpecification:
    if not isinstance(value, dict) or set(value) != _STRATEGY_SPECIFICATION_FIELDS:
        raise StrategyResearchError("Professor's strategy specification did not match the allowlisted schema")
    try:
        return AdaptiveStrategySpecification(**value)
    except (TypeError, ValueError):
        raise StrategyResearchError("Professor's strategy specification contains unsupported or unsafe values") from None


@dataclass(frozen=True)
class StrategyResearchRequest:
    objective: str
    market_scope: tuple[str, ...] = tuple(sorted(ASSET_CLASSES))
    timeframes: tuple[str, ...] = ("1h", "4h", "1d")
    strategy_style: str = "adaptive"

    def __post_init__(self) -> None:
        if not isinstance(self.objective, str) or not self.objective.strip() or len(self.objective) > 1_000:
            raise ValueError("objective must contain 1-1000 characters")
        if not isinstance(self.market_scope, tuple) or not self.market_scope:
            raise ValueError("market_scope must be a non-empty tuple")
        if (
            any(not isinstance(item, str) for item in self.market_scope)
            or len(set(self.market_scope)) != len(self.market_scope)
            or not set(self.market_scope) <= ASSET_CLASSES
        ):
            raise ValueError("market_scope contains unsupported or duplicate asset classes")
        if not isinstance(self.timeframes, tuple) or not self.timeframes:
            raise ValueError("timeframes must be a non-empty tuple")
        if (
            any(not isinstance(item, str) for item in self.timeframes)
            or len(set(self.timeframes)) != len(self.timeframes)
            or not set(self.timeframes) <= TIMEFRAMES
        ):
            raise ValueError("timeframes contains unsupported or duplicate intervals")
        if self.strategy_style != "adaptive":
            raise ValueError("Only the adaptive strategy research style is currently supported")


@dataclass(frozen=True)
class ProfessorStrategyCandidate:
    candidate_version: str
    name: str
    hypothesis: str
    market_scope: tuple[str, ...]
    timeframes: tuple[str, ...]
    entry_hypotheses: tuple[str, ...]
    exit_hypotheses: tuple[str, ...]
    risk_controls: tuple[str, ...]
    evaluation_plan: tuple[str, ...]
    failure_modes: tuple[str, ...]
    data_requirements: tuple[str, ...]
    assumptions: tuple[str, ...]
    evidence_citations: tuple[str, ...]
    professor_provider: str
    professor_model: str
    strategy_specification: AdaptiveStrategySpecification = AdaptiveStrategySpecification()
    reasoning_status: str = "ready"
    approval_status: str = "pending_review"
    execution_enabled: bool = False

    def to_record(self) -> dict[str, Any]:
        """Return a JSON-safe, non-executable candidate record."""
        return {
            "candidate_version": self.candidate_version,
            "name": self.name,
            "hypothesis": self.hypothesis,
            "market_scope": list(self.market_scope),
            "timeframes": list(self.timeframes),
            "strategy_specification": self.strategy_specification.to_record(),
            "entry_hypotheses": list(self.entry_hypotheses),
            "exit_hypotheses": list(self.exit_hypotheses),
            "risk_controls": list(self.risk_controls),
            "evaluation_plan": list(self.evaluation_plan),
            "failure_modes": list(self.failure_modes),
            "data_requirements": list(self.data_requirements),
            "assumptions": list(self.assumptions),
            "evidence_citations": list(self.evidence_citations),
            "professor_provider": self.professor_provider,
            "professor_model": self.professor_model,
            "reasoning_status": self.reasoning_status,
            "approval_status": self.approval_status,
            "execution_enabled": self.execution_enabled,
        }


def _bounded_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_TEXT_CHARS:
        raise StrategyResearchError(f"{field} must be a non-empty string of at most {MAX_TEXT_CHARS} characters")
    cleaned = value.strip()
    if _FORBIDDEN_MARKERS.search(cleaned):
        raise StrategyResearchError(f"{field} contains a prohibited execution or credential instruction")
    return cleaned


def _text_list(value: Any, field: str, *, minimum: int = 1) -> tuple[str, ...]:
    if not isinstance(value, list) or not minimum <= len(value) <= MAX_ITEMS:
        raise StrategyResearchError(f"{field} must contain {minimum}-{MAX_ITEMS} items")
    return tuple(_bounded_text(item, field) for item in value)


def parse_strategy_candidate(
    raw: str,
    request: StrategyResearchRequest,
    *,
    provider: str,
    model: str,
    allowed_evidence_ids: tuple[str, ...] = (),
) -> ProfessorStrategyCandidate:
    """Parse strict JSON; model output is data, never code or authority."""
    if not isinstance(raw, str) or len(raw) > MAX_CANDIDATE_JSON_CHARS:
        raise StrategyResearchError("Professor's strategy candidate exceeded the size limit")
    try:
        payload = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        raise StrategyResearchError("Professor's strategy candidate was not valid JSON") from None
    if not isinstance(payload, dict) or set(payload) != _REQUIRED_FIELDS:
        raise StrategyResearchError("Professor's strategy candidate did not match the required schema")
    scope = payload["market_scope"]
    intervals = payload["timeframes"]
    if (
        not isinstance(scope, list)
        or any(not isinstance(item, str) for item in scope)
        or set(scope) != set(request.market_scope)
        or len(scope) != len(request.market_scope)
    ):
        raise StrategyResearchError("Professor's candidate changed the requested market scope")
    if (
        not isinstance(intervals, list)
        or any(not isinstance(item, str) for item in intervals)
        or set(intervals) != set(request.timeframes)
        or len(intervals) != len(request.timeframes)
    ):
        raise StrategyResearchError("Professor's candidate changed the requested timeframes")
    strategy_specification = _parse_strategy_specification(payload["strategy_specification"])
    if not isinstance(provider, str) or not provider.strip() or len(provider) > 64:
        raise StrategyResearchError("A valid Professor provider identity is required")
    if not isinstance(model, str) or not model.strip() or len(model) > 128:
        raise StrategyResearchError("A valid Professor model identity is required")
    citations = _text_list(payload["evidence_citations"], "evidence_citations", minimum=0)
    if set(citations) != set(allowed_evidence_ids) or len(citations) != len(allowed_evidence_ids):
        raise StrategyResearchError("Professor candidate evidence citations do not match attached approved evidence")
    return ProfessorStrategyCandidate(
        candidate_version="professor-strategy-proposal-v2",
        name=_bounded_text(payload["name"], "name"),
        hypothesis=_bounded_text(payload["hypothesis"], "hypothesis"),
        market_scope=tuple(sorted(scope)),
        timeframes=tuple(sorted(intervals)),
        strategy_specification=strategy_specification,
        entry_hypotheses=_text_list(payload["entry_hypotheses"], "entry_hypotheses"),
        exit_hypotheses=_text_list(payload["exit_hypotheses"], "exit_hypotheses"),
        risk_controls=_text_list(payload["risk_controls"], "risk_controls"),
        evaluation_plan=_text_list(payload["evaluation_plan"], "evaluation_plan"),
        failure_modes=_text_list(payload["failure_modes"], "failure_modes"),
        data_requirements=_text_list(payload["data_requirements"], "data_requirements"),
        assumptions=_text_list(payload["assumptions"], "assumptions"),
        evidence_citations=citations,
        professor_provider=provider.strip(),
        professor_model=model.strip(),
    )


class ProfessorStrategyWorkshop:
    """Ask the existing Professor reasoning service to develop a research candidate."""

    def __init__(self, reasoning: ConversationService) -> None:
        if not isinstance(reasoning, ConversationService):
            raise TypeError("The existing Professor ConversationService is required")
        self._reasoning = reasoning

    def propose(
        self,
        request: StrategyResearchRequest,
        *,
        approved_memory: tuple[dict, ...] = (),
    ) -> ProfessorStrategyCandidate:
        if not isinstance(request, StrategyResearchRequest):
            raise TypeError("A validated StrategyResearchRequest is required")
        if not self._reasoning.is_configured:
            raise ConversationNotConfigured("Professor reasoning is not configured")
        schema = {
            "name": "short descriptive strategy name",
            "hypothesis": "testable market hypothesis",
            "market_scope": list(request.market_scope),
            "timeframes": list(request.timeframes),
            "strategy_specification": {
                "family": "adaptive_regime_v1",
                "fast_window": 3,
                "slow_window": 8,
                "momentum_window": 5,
                "trend_threshold_bps": 50,
                "momentum_threshold_bps": 20,
                "high_volatility_threshold_bps": 400,
                "direction": "long_only",
                "signal_timing": "next_completed_bar_open",
            },
            "entry_hypotheses": ["research hypothesis, not executable instruction"],
            "exit_hypotheses": ["research hypothesis, not executable instruction"],
            "risk_controls": ["risk control to test"],
            "evaluation_plan": ["objective validation step"],
            "failure_modes": ["condition that invalidates the hypothesis"],
            "data_requirements": ["validated data requirement"],
            "assumptions": ["explicit assumption"],
            "evidence_citations": ["exact document_id values from Professor approved evidence; use an empty array only when no evidence is attached"],
        }
        context = (
            "Produce a research-only strategy candidate. Return ONLY one JSON object "
            "matching this exact schema; no markdown, code, extra keys or commentary.\n"
            + json.dumps(schema, separators=(",", ":"))
            + "\nCopy every attached approved evidence document_id exactly into evidence_citations. Do not invent citations.\n"
            + "The strategy_specification must use only the fixed adaptive_regime_v1 family, integer parameter ranges, long_only direction and next_completed_bar_open timing. It is declarative data, never code.\n"
            + "The strategy style is adaptive: it must describe how hypotheses are "
            "reassessed across changing regimes rather than assume one fixed market rule. "
            "Do not claim profitability. Distinguish hypotheses from established facts."
        )
        constraints = (
            "Research proposal only; no executable code, orders, broker access, credentials or external actions.",
            "Use only the requested asset classes and timeframes.",
            "Include explicit failure modes, validation steps and risk controls.",
            "Do not treat generated hypotheses as approved memory or a production strategy.",
        )
        result = self._reasoning.reason(
            CognitiveRequest(
                task="Research and outline an adaptive multi-market trading strategy candidate.",
                user_goal=request.objective,
                context=context,
                constraints=constraints,
            ),
            approved_memory=approved_memory,
            evidence_limit=1,
        )
        if result.status != "ready" or result.critique is None or not result.critique.accepted_for_delivery:
            findings = () if result.critique is None else result.critique.findings
            coverage = None if result.critique is None else result.critique.goal_coverage
            raise StrategyResearchError(
                "Professor's reasoning review did not accept the strategy proposal "
                f"(status={result.status}, goal_coverage={coverage}, findings={findings})"
            )
        return parse_strategy_candidate(
            result.answer,
            request,
            provider=result.provider or "",
            model=result.model or "",
            allowed_evidence_ids=tuple(
                item["document_id"] for item in result.preparation.evidence
                if isinstance(item, dict) and isinstance(item.get("document_id"), str)
            ),
        )
