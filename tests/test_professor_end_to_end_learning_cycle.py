"""Exercise the complete feedback -> independent review -> memory approval cycle.

The test uses the existing authenticated HTTP routers and one isolated SQLite
database. It proves the guarded persistence lifecycle, not semantic model
improvement or autonomous self-training.
"""
import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas_engine.http_identity import require_verified_principal
from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.professor_evaluation_api import router as evaluation_router
from atlas_engine.professor_lesson_review_api import router as lesson_router
from atlas_engine.professor_memory_api import router as memory_router
from atlas_engine.tenant_conversation_repository import initialize_tenant_conversation_schema
from atlas_engine.tenant_evaluation_repository import initialize_tenant_evaluation_schema
from atlas_engine.tenant_lesson_review import initialize_tenant_lesson_review_schema
from atlas_engine.tenant_professor_memory import (
    TenantProfessorMemoryRepository,
    initialize_tenant_memory_schema,
)


OWNER_SCOPES = frozenset({
    "conversations:read", "conversations:write",
    "evaluations:read", "evaluations:write",
    "lessons:propose", "lessons:read",
    "memory:propose", "memory:read", "memory:approve",
})
REVIEWER_SCOPES = frozenset({"lessons:approve", "lessons:read"})


def identity(subject, scopes):
    return RequestPrincipal(
        "https://issuer.example.test", subject, "tenant-professor-test",
        True, scopes,
    )


def build_client(database_path, principal):
    app = FastAPI()
    app.state.tenant_data_path = str(database_path)
    app.dependency_overrides[require_verified_principal] = lambda: principal
    app.include_router(evaluation_router)
    app.include_router(lesson_router)
    app.include_router(memory_router)
    return TestClient(app)


def test_feedback_is_reviewed_twice_before_it_enters_retrievable_memory(tmp_path):
    database_path = tmp_path / "professor-learning-cycle.sqlite"
    db = sqlite3.connect(database_path)
    db.row_factory = sqlite3.Row
    initialize_tenant_conversation_schema(db)
    initialize_tenant_evaluation_schema(db)
    initialize_tenant_lesson_review_schema(db)
    initialize_tenant_memory_schema(db)
    db.execute(
        """INSERT INTO tenant_professor_conversations
           (conversation_id,tenant_id,owner_key,created_at,updated_at)
           VALUES('conversation-1','tenant-professor-test',
                  'PLACEHOLDER_OWNER_KEY','2026-12-24','2026-12-24')"""
    ) if False else None
    db.close()

    # The evaluation endpoint checks conversation ownership, so create it
    # through the repository under the same verified owner identity.
    from atlas_engine.tenant_conversation_repository import TenantConversationRepository
    owner_identity = identity("owner", OWNER_SCOPES)
    db = sqlite3.connect(database_path)
    db.row_factory = sqlite3.Row
    TenantConversationRepository(db, owner_identity).create("conversation-1")
    db.close()

    owner = build_client(database_path, owner_identity)
    reviewer = build_client(database_path, identity("independent-reviewer", REVIEWER_SCOPES))

    feedback = owner.post("/professor/tenant/evaluations", json={
        "subject_type": "conversation",
        "subject_id": "conversation-1",
        "outcome": "not_helpful",
        "rating": 2,
        "note": "The answer omitted the requested ordered implementation steps.",
    })
    assert feedback.status_code == 201
    feedback_data = feedback.json()
    candidate = feedback_data["learning_candidate"]
    assert candidate["status"] == "pending"
    assert candidate["runtime_promotion"] == "disabled"
    candidate_id = candidate["candidate_id"]

    # The proposer cannot self-approve; an independently authenticated
    # reviewer makes the first explicit decision.
    self_approval = owner.post(
        f"/professor/tenant/lessons/{candidate_id}/decision",
        json={"decision": "approved", "rationale": "Self-approval must fail."},
    )
    assert self_approval.status_code == 403

    reviewed = reviewer.post(
        f"/professor/tenant/lessons/{candidate_id}/decision",
        json={"decision": "approved", "rationale": "Feedback is suitable for owner review."},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["runtime_promotion"] == "disabled"

    memory_proposal = owner.post(
        f"/professor/tenant/lessons/{candidate_id}/memory-proposal",
        json={"retention_days": 30},
    )
    assert memory_proposal.status_code == 201
    proposal_id = memory_proposal.json()["proposal_id"]
    assert memory_proposal.json()["status"] == "pending"
    assert memory_proposal.json()["approval_required"] is True

    # A candidate approved by an independent reviewer is still not trusted
    # memory until the owner explicitly approves the separate memory proposal.
    db = sqlite3.connect(database_path)
    db.row_factory = sqlite3.Row
    memory = TenantProfessorMemoryRepository(db, owner_identity)
    assert memory.retrieve("ordered implementation steps") == ()
    db.close()

    approved = owner.post(
        f"/professor/memory/proposals/{proposal_id}/decision",
        json={"decision": "approved", "rationale": "Owner explicitly accepts this lesson."},
    )
    assert approved.status_code == 200
    assert approved.json()["retrieval_enabled"] is True

    db = sqlite3.connect(database_path)
    db.row_factory = sqlite3.Row
    retrieved = TenantProfessorMemoryRepository(db, owner_identity).retrieve(
        "ordered implementation steps"
    )
    assert len(retrieved) == 1
    assert retrieved[0]["proposal_id"] == proposal_id
    db.close()
