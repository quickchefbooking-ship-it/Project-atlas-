import hashlib
import json
import sqlite3
from dataclasses import replace

import pytest

from atlas_engine.identity_policy import AuthorizationDenied, RequestPrincipal
from atlas_engine.professor_strategy_workshop import (
    ProfessorStrategyCandidate,
    StrategyResearchRequest,
)
from atlas_engine.tenant_professor_memory import (
    TenantProfessorMemoryRepository,
    initialize_tenant_memory_schema,
)
from atlas_engine.professor_strategy_review import (
    ProfessorStrategyResearchService,
    StrategyCandidateNotFound,
    StrategyReviewConflict,
    TenantStrategyReviewRepository,
    initialize_tenant_strategy_review_schema,
)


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
        candidate_version="professor-strategy-proposal-v1",
        name="Adaptive regime research",
        hypothesis="Test whether regime-aware entries improve decision quality.",
        market_scope=("crypto", "equities"),
        timeframes=("1h", "4h"),
        entry_hypotheses=("Enter only after completed-bar regime confirmation.",),
        exit_hypotheses=("Exit when the regime invalidates the entry hypothesis.",),
        risk_controls=("Cap exposure and daily loss before simulation.",),
        evaluation_plan=("Use chronological walk-forward tests with fees and slippage.",),
        failure_modes=("Reject results dependent on one asset or one period.",),
        data_requirements=("Require validated completed OHLCV and source provenance.",),
        assumptions=("No profitability is assumed.",),
        evidence_citations=("approved-doc-1",),
        professor_provider="fixture",
        professor_model="professor-test-v1",
    )


@pytest.fixture
def db():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    yield connection
    connection.close()


def repository(db, who):
    initialize_tenant_strategy_review_schema(db)
    return TenantStrategyReviewRepository(db, who)


def test_professor_candidate_is_stored_as_pending_with_immutable_provenance(db):
    repo = repository(db, principal("alice"))
    saved = repo.propose(candidate())

    assert saved.status == "pending_review"
    assert saved.candidate["approval_status"] == "pending_review"
    assert saved.candidate["execution_enabled"] is False
    assert saved.candidate["evidence_citations"] == ["approved-doc-1"]
    canonical = json.dumps(saved.candidate, sort_keys=True, ensure_ascii=False,
                           allow_nan=False, separators=(",", ":"))
    assert saved.content_sha256 == hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def test_only_professor_strategy_candidate_objects_can_be_persisted(db):
    repo = repository(db, principal("alice"))
    with pytest.raises(TypeError, match="ProfessorStrategyCandidate"):
        repo.propose({"name": "caller supplied strategy"})


@pytest.mark.parametrize("candidate_change", [
    {"approval_status": "approved"},
    {"execution_enabled": True},
    {"reasoning_status": "failed"},
])
def test_invalid_or_preapproved_candidate_is_rejected(db, candidate_change):
    repo = repository(db, principal("alice"))
    with pytest.raises(ValueError):
        repo.propose(replace(candidate(), **candidate_change))


def test_proposal_requires_explicit_scope(db):
    repo = repository(db, principal("alice", {"strategies:read"}))
    with pytest.raises(AuthorizationDenied):
        repo.propose(candidate())


def test_only_an_independent_same_tenant_reviewer_can_approve(db):
    owner = repository(db, principal("alice"))
    saved = owner.propose(candidate())

    with pytest.raises(PermissionError, match="(?i)independent"):
        owner.review(saved.candidate_id, decision="approved", rationale="Self approval")

    reviewer = repository(db, principal("bob", {"strategies:review", "strategies:read"}))
    decision = reviewer.review(
        saved.candidate_id, decision="approved",
        rationale="Reviewed the hypothesis, evidence and risk controls.",
    )
    assert decision.decision == "approved"
    assert decision.reviewer_subject == "bob"
    assert reviewer.get_for_review(saved.candidate_id).status == "approved"


def test_cross_tenant_reviewer_cannot_see_or_decide_candidate(db):
    owner = repository(db, principal("alice"))
    saved = owner.propose(candidate())
    other = repository(db, principal("mallory", {"strategies:review", "strategies:read"}, "tenant-b"))

    with pytest.raises(StrategyCandidateNotFound):
        other.review(saved.candidate_id, decision="approved", rationale="Wrong tenant")
    with pytest.raises(StrategyCandidateNotFound):
        other.get_for_review(saved.candidate_id)


def test_candidate_and_decision_rows_are_append_only(db):
    repo = repository(db, principal("alice"))
    saved = repo.propose(candidate())
    reviewer = repository(db, principal("bob"))
    reviewer.review(saved.candidate_id, decision="rejected", rationale="Insufficient evidence.")

    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        db.execute(
            "UPDATE tenant_professor_strategy_candidates SET candidate_json='{}' WHERE candidate_id=?",
            (saved.candidate_id,),
        )
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute(
            "UPDATE tenant_professor_strategy_decisions SET rationale='changed' WHERE candidate_id=?",
            (saved.candidate_id,),
        )
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute(
            "DELETE FROM tenant_professor_strategy_decisions WHERE candidate_id=?",
            (saved.candidate_id,),
        )


def test_candidate_accepts_only_one_final_review_decision(db):
    owner = repository(db, principal("alice"))
    saved = owner.propose(candidate())
    reviewer = repository(db, principal("bob"))
    reviewer.review(saved.candidate_id, decision="approved", rationale="Approved for later paper review.")
    with pytest.raises(StrategyReviewConflict):
        repository(db, principal("carol")).review(
            saved.candidate_id, decision="rejected", rationale="Changed my mind."
        )


def test_approved_candidate_is_still_non_executable_and_not_promoted(db):
    owner = repository(db, principal("alice"))
    saved = owner.propose(candidate())
    repository(db, principal("bob")).review(
        saved.candidate_id, decision="approved", rationale="Independent review passed."
    )
    approved = owner.get_approved_owned(saved.candidate_id)

    assert approved.status == "approved"
    assert approved.candidate["execution_enabled"] is False
    assert approved.candidate["approval_status"] == "pending_review"
    assert approved.runtime_promotion == "disabled"


def test_research_service_generates_candidate_through_professor_before_persisting(db):
    class Workshop:
        def __init__(self):
            self.calls = []

        def propose(self, request, *, approved_memory=()):
            self.calls.append((request, tuple(approved_memory)))
            return candidate()

    workshop = Workshop()
    repo = repository(db, principal("alice"))
    service = ProfessorStrategyResearchService(workshop, repo)
    request = StrategyResearchRequest(objective="Research an adaptive strategy.")

    saved = service.propose(request)

    assert workshop.calls == [(request, ())]
    assert saved.candidate["name"] == "Adaptive regime research"
    assert saved.status == "pending_review"


def test_review_requires_reasoned_decision_and_valid_decision_value(db):
    repo = repository(db, principal("alice"))
    saved = repo.propose(candidate())
    reviewer = repository(db, principal("bob"))
    with pytest.raises(ValueError, match="decision"):
        reviewer.review(saved.candidate_id, decision="maybe", rationale="Not final.")
    with pytest.raises(ValueError, match="rationale"):
        reviewer.review(saved.candidate_id, decision="approved", rationale=" ")


def test_review_queue_is_tenant_scoped_and_owner_list_is_private(db):
    owner = repository(db, principal("alice"))
    saved = owner.propose(candidate())
    same_tenant_reviewer = repository(db, principal("bob", {"strategies:review", "strategies:read"}))

    assert [item.candidate_id for item in same_tenant_reviewer.list_pending_for_review()] == [saved.candidate_id]
    assert same_tenant_reviewer.list_owned() == ()


def test_candidate_digest_is_rechecked_when_reading_storage(db):
    owner = repository(db, principal("alice"))
    saved = owner.propose(candidate())
    db.execute("DROP TRIGGER professor_strategy_candidates_no_update")
    db.execute(
        "UPDATE tenant_professor_strategy_candidates SET candidate_json='{}' WHERE candidate_id=?",
        (saved.candidate_id,),
    )

    reviewer = repository(db, principal("bob"))
    with pytest.raises(ValueError, match="digest"):
        reviewer.get_for_review(saved.candidate_id)


def test_research_service_uses_only_approved_owner_memory_through_professor(db):
    scopes = {
        "strategies:propose", "strategies:read", "strategies:review",
        "memory:propose", "memory:approve", "memory:read",
    }
    who = principal("alice", scopes)
    initialize_tenant_strategy_review_schema(db)
    initialize_tenant_memory_schema(db)
    strategy_repo = TenantStrategyReviewRepository(db, who)
    memory_repo = TenantProfessorMemoryRepository(db, who)

    memory_repo.propose(
        "approved-strategy-memory",
        category="trading",
        title="Adaptive crypto regime research",
        content="Use completed-bar regime confirmation, walk-forward evaluation and bounded risk controls.",
    )
    memory_repo.decide(
        "approved-strategy-memory",
        decision="approved",
        rationale="Evidence reviewed and approved for Professor memory.",
    )
    memory_repo.propose(
        "pending-strategy-memory",
        category="trading",
        title="Unreviewed adaptive strategy idea",
        content="Unreviewed idea must not be included in Professor context.",
    )

    class Workshop:
        def __init__(self):
            self.memory = None

        def propose(self, request, *, approved_memory=()):
            self.memory = approved_memory
            return candidate()

    workshop = Workshop()
    service = ProfessorStrategyResearchService(
        workshop, strategy_repo, memory_repository=memory_repo
    )
    service.propose(StrategyResearchRequest(
        objective="Research adaptive crypto regime strategy using walk-forward evaluation."
    ))

    assert isinstance(workshop.memory, tuple)
    assert [item["proposal_id"] for item in workshop.memory] == ["approved-strategy-memory"]
    assert workshop.memory[0]["category"] == "trading"


def test_research_service_rejects_memory_repository_from_another_owner_or_tenant(db):
    scopes = {
        "strategies:propose", "strategies:read", "strategies:review",
        "memory:propose", "memory:approve", "memory:read",
    }
    owner = principal("alice", scopes)
    other_owner = principal("bob", scopes)
    initialize_tenant_strategy_review_schema(db)
    initialize_tenant_memory_schema(db)
    strategy_repo = TenantStrategyReviewRepository(db, owner)
    other_memory_repo = TenantProfessorMemoryRepository(db, other_owner)
    other_tenant = principal("alice", scopes, tenant="tenant-b")
    other_tenant_memory_repo = TenantProfessorMemoryRepository(db, other_tenant)

    class Workshop:
        def propose(self, request, *, approved_memory=()):
            return candidate()

    with pytest.raises(ValueError, match="same verified tenant and owner"):
        ProfessorStrategyResearchService(
            Workshop(), strategy_repo, memory_repository=other_memory_repo
        )
    with pytest.raises(ValueError, match="same verified tenant and owner"):
        ProfessorStrategyResearchService(
            Workshop(), strategy_repo, memory_repository=other_tenant_memory_repo
        )


def test_research_service_requires_memory_read_scope_when_memory_repository_is_supplied(db):
    scopes = {
        "strategies:propose", "strategies:read", "strategies:review",
        "memory:propose", "memory:approve",
    }
    who = principal("alice", scopes)
    initialize_tenant_strategy_review_schema(db)
    initialize_tenant_memory_schema(db)
    strategy_repo = TenantStrategyReviewRepository(db, who)
    memory_repo = TenantProfessorMemoryRepository(db, who)

    class Workshop:
        def propose(self, request, *, approved_memory=()):
            return candidate()

    service = ProfessorStrategyResearchService(
        Workshop(), strategy_repo, memory_repository=memory_repo
    )
    with pytest.raises(PermissionError):
        service.propose(StrategyResearchRequest(
            objective="Research adaptive crypto regime strategy."
        ))
