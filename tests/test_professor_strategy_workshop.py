import json
import re

import pytest

from atlas_engine.conversation_contract import ConversationOutput
from atlas_engine.conversation_service import ConversationNotConfigured, ConversationService
from atlas_engine.professor_strategy_workshop import (
    ProfessorStrategyWorkshop,
    StrategyResearchError,
    StrategyResearchRequest,
    parse_strategy_candidate,
)


OBJECTIVE = (
    "Develop a disciplined adaptive strategy across multiple asset classes "
    "using tested market regimes and explicit risk controls"
)


def candidate_payload():
    return {
        "name": "Adaptive regime research",
        "hypothesis": (
            "A disciplined adaptive strategy can improve decision quality across "
            "multiple asset classes when market regimes are tested rather than assumed."
        ),
        "market_scope": [
            "crypto", "equities", "forex", "commodities", "indices"
        ],
        "timeframes": ["1h", "4h", "1d"],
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
        "entry_hypotheses": ["Test trend continuation only after a completed-bar regime confirmation."],
        "exit_hypotheses": ["Exit when the observed regime invalidates the original entry hypothesis."],
        "risk_controls": ["Bound exposure, daily loss, drawdown and liquidity before any paper simulation."],
        "evaluation_plan": ["Use chronological walk-forward evaluation and include fees, spread and slippage."],
        "failure_modes": ["Reject the hypothesis when results depend on one asset or one market period."],
        "data_requirements": ["Use validated completed OHLCV candles with source and timestamp provenance."],
        "evidence_citations": [],
        "assumptions": [
            "Use only the requested asset classes and timeframes.",
            "Research proposal only; no executable code, orders, broker access, credentials or external actions.",
            "Include explicit failure modes, validation steps and risk controls.",
            "Do not treat generated hypotheses as approved memory or a production strategy."
        ],
    }


class ProfessorFixtureProvider:
    name = "professor-fixture"

    def __init__(self, answer=None):
        self.calls = []
        self.answer_payload = answer or candidate_payload()
        self.evidence_ids = []

    def respond(self, conversation):
        self.calls.append(conversation)
        if len(self.calls) == 1:
            self.evidence_ids = re.findall(r'"document_id"\s*:\s*"([^"]+)"', conversation.messages[0].content)
            text = json.dumps({
                "steps": [
                    {"step_id": "research", "objective": "Research the adaptive strategy hypothesis"},
                    {"step_id": "validate", "objective": "Validate the risk and evaluation plan", "depends_on": ["research"]},
                ]
            })
        else:
            self.evidence_ids = sorted(set(re.findall(r'"document_id"\s*:\s*"([^"]+)"', conversation.messages[0].content)))
            payload = dict(self.answer_payload)
            payload["evidence_citations"] = self.evidence_ids
            text = json.dumps(payload)
        return ConversationOutput(text=text, provider="fixture", model="professor-test-v1")


def test_strategy_proposal_is_generated_through_professor_reasoning_pipeline():
    provider = ProfessorFixtureProvider()
    workshop = ProfessorStrategyWorkshop(ConversationService(provider))
    request = StrategyResearchRequest(objective=OBJECTIVE)

    candidate = workshop.propose(request)

    assert len(provider.calls) == 2
    assert "THE PROFESSOR" in provider.calls[0].messages[0].content
    assert candidate.market_scope == tuple(sorted(request.market_scope))
    assert candidate.timeframes == tuple(sorted(request.timeframes))
    assert candidate.approval_status == "pending_review"
    assert candidate.execution_enabled is False
    assert candidate.professor_provider == "fixture"
    assert candidate.professor_model == "professor-test-v1"
    assert candidate.evidence_citations == tuple(provider.evidence_ids)


def test_strategy_candidate_rejects_extra_fields_and_executable_code():
    request = StrategyResearchRequest(objective=OBJECTIVE)
    payload = candidate_payload()
    payload["python_code"] = "place_order()"

    with pytest.raises(StrategyResearchError, match="required schema"):
        parse_strategy_candidate(
            json.dumps(payload), request, provider="fixture", model="fixture-v1"
        )


def test_strategy_candidate_rejects_market_scope_drift():
    request = StrategyResearchRequest(objective=OBJECTIVE)
    payload = candidate_payload()
    payload["market_scope"] = ["crypto"]

    with pytest.raises(StrategyResearchError, match="market scope"):
        parse_strategy_candidate(
            json.dumps(payload), request, provider="fixture", model="fixture-v1"
        )


def test_strategy_candidate_rejects_credential_or_live_execution_language():
    request = StrategyResearchRequest(objective=OBJECTIVE)
    payload = candidate_payload()
    payload["risk_controls"] = ["Use the broker credential to place order immediately."]

    with pytest.raises(StrategyResearchError, match="prohibited"):
        parse_strategy_candidate(
            json.dumps(payload), request, provider="fixture", model="fixture-v1"
        )


def test_workshop_fails_closed_when_professor_provider_is_not_configured():
    workshop = ProfessorStrategyWorkshop(ConversationService())

    with pytest.raises(ConversationNotConfigured):
        workshop.propose(StrategyResearchRequest(objective=OBJECTIVE))


def test_research_request_rejects_unsupported_asset_classes_and_strategy_styles():
    with pytest.raises(ValueError, match="unsupported"):
        StrategyResearchRequest(objective=OBJECTIVE, market_scope=("crypto", "meme-token"))
    with pytest.raises(ValueError, match="adaptive"):
        StrategyResearchRequest(objective=OBJECTIVE, strategy_style="fixed")


def test_candidate_record_is_non_executable_and_json_serializable():
    request = StrategyResearchRequest(objective=OBJECTIVE)
    candidate = parse_strategy_candidate(
        json.dumps(candidate_payload()), request, provider="fixture", model="fixture-v1"
    )

    record = candidate.to_record()

    assert record["execution_enabled"] is False
    assert record["approval_status"] == "pending_review"
    assert record["evidence_citations"] == []
    assert json.loads(json.dumps(record))["market_scope"] == list(candidate.market_scope)


def test_research_request_rejects_non_string_scope_values():
    with pytest.raises(ValueError, match="unsupported"):
        StrategyResearchRequest(objective=OBJECTIVE, market_scope=(["crypto"],))
    with pytest.raises(ValueError, match="unsupported"):
        StrategyResearchRequest(objective=OBJECTIVE, timeframes=([ "1h" ],))


def test_candidate_parser_rejects_non_string_market_scope_values():
    request = StrategyResearchRequest(objective=OBJECTIVE)
    payload = candidate_payload()
    payload["market_scope"][0] = ["crypto"]

    with pytest.raises(StrategyResearchError, match="market scope"):
        parse_strategy_candidate(
            json.dumps(payload), request, provider="fixture", model="fixture-v1"
        )


def test_candidate_parser_rejects_invented_evidence_citations():
    request = StrategyResearchRequest(objective=OBJECTIVE)
    payload = candidate_payload()
    payload["evidence_citations"] = ["invented-document"]

    with pytest.raises(StrategyResearchError, match="do not match"):
        parse_strategy_candidate(
            json.dumps(payload), request, provider="fixture", model="fixture-v1",
            allowed_evidence_ids=("approved-document",),
        )


def test_candidate_parser_requires_every_attached_evidence_citation():
    request = StrategyResearchRequest(objective=OBJECTIVE)
    payload = candidate_payload()

    with pytest.raises(StrategyResearchError, match="do not match"):
        parse_strategy_candidate(
            json.dumps(payload), request, provider="fixture", model="fixture-v1",
            allowed_evidence_ids=("approved-document",),
        )


def test_professor_candidate_contains_a_bounded_declarative_strategy_specification():
    request = StrategyResearchRequest(objective=OBJECTIVE)
    candidate = parse_strategy_candidate(
        json.dumps(candidate_payload()), request, provider="fixture", model="fixture-v1"
    )

    spec = candidate.strategy_specification
    assert spec.family == "adaptive_regime_v1"
    assert spec.fast_window == 3
    assert spec.slow_window == 8
    assert spec.momentum_window == 5
    assert spec.trend_threshold_bps == 50
    assert spec.momentum_threshold_bps == 20
    assert spec.high_volatility_threshold_bps == 400
    assert spec.direction == "long_only"
    assert spec.signal_timing == "next_completed_bar_open"
    assert candidate.to_record()["strategy_specification"]["fast_window"] == 3


@pytest.mark.parametrize("field,value", [
    ("family", "arbitrary_python"),
    ("direction", "short_and_long"),
    ("signal_timing", "immediate_market_order"),
    ("fast_window", True),
    ("fast_window", 1),
    ("slow_window", 3),
    ("momentum_window", 0),
    ("trend_threshold_bps", 0),
    ("momentum_threshold_bps", 501),
    ("high_volatility_threshold_bps", 2001),
])
def test_strategy_specification_rejects_unsupported_or_unsafe_values(field, value):
    request = StrategyResearchRequest(objective=OBJECTIVE)
    payload = candidate_payload()
    payload["strategy_specification"][field] = value

    with pytest.raises(StrategyResearchError):
        parse_strategy_candidate(
            json.dumps(payload), request, provider="fixture", model="fixture-v1"
        )


def test_strategy_specification_rejects_extra_executable_fields():
    request = StrategyResearchRequest(objective=OBJECTIVE)
    payload = candidate_payload()
    payload["strategy_specification"]["code"] = "place_order()"

    with pytest.raises(StrategyResearchError, match="specification"):
        parse_strategy_candidate(
            json.dumps(payload), request, provider="fixture", model="fixture-v1"
        )


def test_strategy_workshop_passes_approved_memory_into_main_professor_reasoning_context():
    provider = ProfessorFixtureProvider()
    workshop = ProfessorStrategyWorkshop(ConversationService(provider))
    approved_memory = ({
        "proposal_id": "memory-adaptive-001",
        "category": "trading",
        "title": "Approved adaptive strategy lesson",
        "content": "Use completed bars and walk-forward evaluation; reject look-ahead bias.",
        "matched_terms": ["adaptive", "walk-forward"],
        "matched_fields": ["title", "content"],
    },)

    workshop.propose(
        StrategyResearchRequest(objective=OBJECTIVE),
        approved_memory=approved_memory,
    )

    assert len(provider.calls) == 2
    assert "Approved adaptive strategy lesson" in provider.calls[0].messages[0].content
    assert "reject look-ahead bias" in provider.calls[0].messages[0].content
