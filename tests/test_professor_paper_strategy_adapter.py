import sqlite3
from decimal import Decimal

import pytest

from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.professor_strategy_review import (
    StrategyCandidateNotFound,
    TenantStrategyReviewRepository,
    initialize_tenant_strategy_review_schema,
)
from atlas_engine.professor_strategy_workshop import (
    AdaptiveStrategySpecification,
    ProfessorStrategyCandidate,
)
from atlas_engine.professor_paper_strategy_adapter import ProfessorPaperStrategyAdapter


def principal(subject, scopes=None, tenant="tenant-a"):
    return RequestPrincipal(
        issuer="https://issuer.example.test",
        subject=subject,
        tenant_id=tenant,
        membership_active=True,
        scopes=frozenset(scopes or {
            "strategies:propose", "strategies:read", "strategies:review"
        }),
    )


def candidate():
    return ProfessorStrategyCandidate(
        candidate_version="professor-strategy-proposal-v2",
        name="Adaptive regime research",
        hypothesis="Test regime-aware decisions across multiple supported markets.",
        market_scope=("crypto", "equities", "forex", "commodities", "indices"),
        timeframes=("1h", "4h", "1d"),
        entry_hypotheses=("Test trend continuation after a completed-bar confirmation.",),
        exit_hypotheses=("Exit when the observed regime invalidates the entry hypothesis.",),
        risk_controls=("Use bounded portfolio exposure and loss limits.",),
        evaluation_plan=("Use chronological walk-forward evaluation with execution costs.",),
        failure_modes=("Reject results dependent on one asset or one market period.",),
        data_requirements=("Use validated OHLCV with source provenance.",),
        assumptions=("No profitability is assumed.",),
        evidence_citations=(),
        professor_provider="fixture",
        professor_model="professor-test-v2",
        strategy_specification=AdaptiveStrategySpecification(
            fast_window=5,
            slow_window=20,
            momentum_window=10,
            trend_threshold_bps=35,
            momentum_threshold_bps=15,
            high_volatility_threshold_bps=500,
        ),
    )


@pytest.fixture
def db():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    initialize_tenant_strategy_review_schema(connection)
    yield connection
    connection.close()


def repositories(db):
    owner = TenantStrategyReviewRepository(db, principal("alice"))
    reviewer = TenantStrategyReviewRepository(db, principal("bob"))
    return owner, reviewer


def approved_candidate(owner, reviewer):
    saved = owner.propose(candidate())
    reviewer.review(
        saved.candidate_id,
        decision="approved",
        rationale="Reviewed the hypothesis, evidence, parameters and risk controls.",
    )
    return saved


def test_adapter_maps_only_independently_approved_candidate_to_paper_contract(db):
    owner, reviewer = repositories(db)
    saved = approved_candidate(owner, reviewer)

    contract = ProfessorPaperStrategyAdapter(owner).prepare(saved.candidate_id)

    assert contract.candidate_id == saved.candidate_id
    assert contract.candidate_sha256 == saved.content_sha256
    assert contract.review_decision == "approved"
    assert contract.reviewer_subject == "bob"
    assert contract.strategy_family == "adaptive_regime_v1"
    assert contract.paper_asset_classes == ("commodity", "crypto", "equity", "etf", "fx", "index")
    assert contract.timeframes == ("1d", "1h", "4h")
    assert contract.parameters["fast_window"] == 5
    assert contract.parameters["slow_window"] == 20
    assert contract.parameters["momentum_window"] == 10
    assert contract.parameters["trend_threshold"] == Decimal("0.0035")
    assert contract.parameters["momentum_threshold"] == Decimal("0.0015")
    assert contract.parameters["high_volatility_threshold"] == Decimal("0.05")
    assert contract.paper_only is True
    assert contract.execution_enabled is False
    assert not hasattr(contract, "place_order")


def test_adapter_rejects_pending_candidate(db):
    owner, reviewer = repositories(db)
    saved = owner.propose(candidate())

    with pytest.raises(StrategyCandidateNotFound):
        ProfessorPaperStrategyAdapter(owner).prepare(saved.candidate_id)


def test_adapter_rejects_rejected_candidate(db):
    owner, reviewer = repositories(db)
    saved = owner.propose(candidate())
    reviewer.review(saved.candidate_id, decision="rejected", rationale="Evidence is insufficient.")

    with pytest.raises(StrategyCandidateNotFound):
        ProfessorPaperStrategyAdapter(owner).prepare(saved.candidate_id)


def test_adapter_cannot_read_another_owner_or_tenant_candidate(db):
    owner, reviewer = repositories(db)
    saved = approved_candidate(owner, reviewer)

    other_owner = TenantStrategyReviewRepository(db, principal("carol"))
    with pytest.raises(StrategyCandidateNotFound):
        ProfessorPaperStrategyAdapter(other_owner).prepare(saved.candidate_id)

    other_tenant = TenantStrategyReviewRepository(db, principal("mallory", tenant="tenant-b"))
    with pytest.raises(StrategyCandidateNotFound):
        ProfessorPaperStrategyAdapter(other_tenant).prepare(saved.candidate_id)


def test_adapter_requires_strategy_read_scope(db):
    owner, reviewer = repositories(db)
    saved = approved_candidate(owner, reviewer)
    read_denied = TenantStrategyReviewRepository(
        db, principal("alice", {"strategies:propose"})
    )

    with pytest.raises(PermissionError):
        ProfessorPaperStrategyAdapter(read_denied).prepare(saved.candidate_id)


def test_adapter_rejects_unsupported_candidate_asset_scope(db):
    owner, reviewer = repositories(db)
    unsupported = ProfessorStrategyCandidate(
        **{
            **candidate().__dict__,
            "market_scope": ("fixed_income",),
        }
    )
    saved = owner.propose(unsupported)
    reviewer.review(saved.candidate_id, decision="approved", rationale="Reviewed.")

    with pytest.raises(ValueError, match="asset"):
        ProfessorPaperStrategyAdapter(owner).prepare(saved.candidate_id)
