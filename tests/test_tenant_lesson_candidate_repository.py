import sqlite3

import pytest

from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.tenant_evaluation_repository import (
    TenantEvaluationRepository, initialize_tenant_evaluation_schema,
)
from atlas_engine.tenant_lesson_candidate_repository import (
    TenantLessonCandidateRepository, initialize_lesson_candidate_schema,
)


def principal(subject="alice", tenant="tenant-a", scopes=None):
    return RequestPrincipal(
        "https://issuer.example.test", subject, tenant, True,
        frozenset(scopes or {"evaluations:write", "evaluations:read", "memory:approve"}),
    )


def setup():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    initialize_tenant_evaluation_schema(db)
    initialize_lesson_candidate_schema(db)
    evaluation = TenantEvaluationRepository(db, principal())
    record = evaluation.record(
        subject_type="task", subject_id="task-1", outcome="not_helpful",
        rating=2, note="The answer omitted a key constraint.",
    )
    return db, record.evaluation_id


def test_candidate_is_pending_until_separately_reviewed():
    db, evaluation_id = setup()
    repo = TenantLessonCandidateRepository(db, principal())
    candidate = repo.propose(
        candidate_id="lesson-1", source_evaluation_id=evaluation_id,
        title="Check constraints", proposed_lesson="Explicitly verify all stated constraints.",
        rationale="Feedback indicates a missed constraint.",
    )
    assert candidate.status == "pending"
    repo.review("lesson-1", decision="accepted_for_memory_review")
    assert repo.list()[0].status == "accepted_for_memory_review"


def test_rejected_candidate_never_becomes_approved_memory():
    db, evaluation_id = setup()
    repo = TenantLessonCandidateRepository(db, principal())
    repo.propose(candidate_id="lesson-2", source_evaluation_id=evaluation_id,
                 title="Candidate", proposed_lesson="Candidate text",
                 rationale="For review only.")
    repo.review("lesson-2", decision="rejected")
    assert repo.list()[0].status == "rejected"
    assert db.execute("SELECT COUNT(*) FROM tenant_professor_memory_proposals").fetchone()[0] == 0


def test_candidate_cannot_be_created_from_another_owners_evaluation():
    db, evaluation_id = setup()
    other = TenantLessonCandidateRepository(db, principal(subject="bob"))
    with pytest.raises(ValueError, match="Source evaluation was not found"):
        other.propose(candidate_id="foreign", source_evaluation_id=evaluation_id,
                      title="Foreign", proposed_lesson="No", rationale="No")


def test_only_owner_with_memory_approval_scope_can_review():
    db, evaluation_id = setup()
    repo = TenantLessonCandidateRepository(db, principal())
    repo.propose(candidate_id="lesson-3", source_evaluation_id=evaluation_id,
                 title="Candidate", proposed_lesson="Candidate text",
                 rationale="For review.")
    no_approval = TenantLessonCandidateRepository(
        db, principal(scopes={"evaluations:read", "evaluations:write"})
    )
    with pytest.raises(Exception) as error:
        no_approval.review("lesson-3", decision="rejected")
    assert error.value.__class__.__name__ == "AuthorizationDenied"


def test_duplicate_review_is_rejected():
    db, evaluation_id = setup()
    repo = TenantLessonCandidateRepository(db, principal())
    repo.propose(candidate_id="lesson-4", source_evaluation_id=evaluation_id,
                 title="Candidate", proposed_lesson="Candidate text",
                 rationale="For review.")
    repo.review("lesson-4", decision="rejected")
    with pytest.raises(ValueError, match="Only pending"):
        repo.review("lesson-4", decision="accepted_for_memory_review")
