"""Full Professor learning-to-department acceptance test.

Exercises the real authenticated API routers in one SQLite database:
feedback -> candidate -> independent review -> owner memory approval ->
Professor delegation -> department boss brief with lesson provenance.
The pending-memory check is made before owner approval. No worker or external
action is enabled by this test.
"""
import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas_engine.capability_registry import CapabilityRegistry
from atlas_engine.conversation_contract import ConversationOutput
from atlas_engine.department_leadership import DepartmentBossDefinition, DepartmentBossRegistry
from atlas_engine.department_reasoning import DepartmentBossReasoningService
from atlas_engine.department_registry import DepartmentDefinition, DepartmentRegistry
from atlas_engine.http_identity import require_verified_principal
from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.professor_delegation_api import router as delegation_router
from atlas_engine.professor_evaluation_api import router as evaluation_router
from atlas_engine.professor_lesson_review_api import router as lesson_router
from atlas_engine.professor_memory_api import router as memory_router
from atlas_engine.tenant_conversation_repository import (
    TenantConversationRepository,
    initialize_tenant_conversation_schema,
)
from atlas_engine.tenant_department_delegations import initialize_department_delegation_schema
from atlas_engine.tenant_evaluation_repository import initialize_tenant_evaluation_schema
from atlas_engine.tenant_lesson_review import initialize_tenant_lesson_review_schema
from atlas_engine.tenant_professor_memory import initialize_tenant_memory_schema


TENANT = "tenant-professor-learning-integration"
OWNER_SCOPES = frozenset({
    "conversations:read", "conversations:write",
    "evaluations:read", "evaluations:write",
    "lessons:propose", "lessons:read", "memory:propose", "memory:read",
    "memory:approve", "professor:chat", "professor:delegate", "hospitality:read",
})
REVIEWER_SCOPES = frozenset({"lessons:approve", "lessons:read"})
TASK = "Prepare a safe school hot buffet plan including allergen cross-contact controls."


def principal(subject, scopes):
    return RequestPrincipal("https://issuer.example.test", subject, TENANT, True, scopes)


class CapturingProvider:
    name = "test-local"

    def __init__(self):
        self.requests = []

    def respond(self, conversation):
        self.requests.append(conversation)
        return ConversationOutput(
            text="Draft plan: apply all approved food-safety requirements and identify evidence.",
            provider="test-local",
            model="fixture-v1",
        )


def make_bosses():
    departments = DepartmentRegistry(
        [DepartmentDefinition(
            module_id="hospitality",
            display_name="Hospitality",
            owner="Hospitality",
            lifecycle_state="active",
            required_scopes=("hospitality:read",),
        )],
        CapabilityRegistry(),
    )
    return DepartmentBossRegistry(
        [DepartmentBossDefinition(
            boss_id="hospitality-boss",
            department_id="hospitality",
            title="Head of Hospitality",
            mandate="Prepare safe food service plans with evidence-based food safety controls.",
            permitted_work_types=("service-report",),
        )],
        departments,
    )


def build_client(database_path, identity, provider):
    app = FastAPI()
    app.state.tenant_data_path = str(database_path)
    app.state.department_boss_registry = make_bosses()
    app.state.tenant_enabled_department_ids = {TENANT: ("hospitality",)}
    app.state.department_reasoning_service = DepartmentBossReasoningService(provider)
    app.dependency_overrides[require_verified_principal] = lambda: identity
    app.include_router(evaluation_router)
    app.include_router(lesson_router)
    app.include_router(memory_router)
    app.include_router(delegation_router)
    return TestClient(app)


def test_feedback_is_reviewed_approved_then_used_by_department_boss(tmp_path):
    database_path = tmp_path / "professor-learning-integration.sqlite"
    db = sqlite3.connect(database_path)
    db.row_factory = sqlite3.Row
    initialize_tenant_conversation_schema(db)
    initialize_tenant_evaluation_schema(db)
    initialize_tenant_lesson_review_schema(db)
    initialize_tenant_memory_schema(db)
    initialize_department_delegation_schema(db)
    owner_identity = principal("owner", OWNER_SCOPES)
    reviewer_identity = principal("independent-reviewer", REVIEWER_SCOPES)
    TenantConversationRepository(db, owner_identity).create("conversation-buffet")
    db.close()

    provider = CapturingProvider()
    owner = build_client(database_path, owner_identity, provider)
    reviewer = build_client(database_path, reviewer_identity, provider)

    feedback = owner.post("/professor/tenant/evaluations", json={
        "subject_type": "conversation",
        "subject_id": "conversation-buffet",
        "outcome": "not_helpful",
        "rating": 2,
        "note": (
            "The buffet plan omitted allergen cross-contact controls and did not "
            "state that hot food must be held above 63C."
        ),
    })
    assert feedback.status_code == 201
    candidate = feedback.json()["learning_candidate"]
    assert candidate["status"] == "pending"
    assert candidate["runtime_promotion"] == "disabled"
    candidate_id = candidate["candidate_id"]

    # The author cannot approve their own proposed lesson.
    self_approval = owner.post(
        f"/professor/tenant/lessons/{candidate_id}/decision",
        json={"decision": "approved", "rationale": "Self approval is prohibited."},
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

    # Create a Professor-issued delegation. Execution remains disabled.
    delegation = owner.post("/professor/delegations", json={
        "department_id": "hospitality",
        "task": TASK,
        "desired_outcome": "A reviewable buffet plan with food-safety controls.",
        "priority": "normal",
        "work_type": "service-report",
    })
    assert delegation.status_code == 201
    delegation_id = delegation.json()["delegation"]["delegation_id"]
    assert delegation.json()["execution_enabled"] is False

    # Independent lesson review is not enough: pending memory must not reach boss.
    pending_brief = owner.post(f"/professor/delegations/{delegation_id}/brief")
    assert pending_brief.status_code == 200
    assert pending_brief.json()["brief"]["lesson_provenance"] == []
    assert "Owner-approved lessons" not in provider.requests[-1].messages[0].content

    # Only the owner's separate memory decision enables retrieval.
    approved = owner.post(
        f"/professor/memory/proposals/{proposal_id}/decision",
        json={"decision": "approved", "rationale": "Owner approves this operational lesson."},
    )
    assert approved.status_code == 200
    assert approved.json()["retrieval_enabled"] is True

    learned_brief = owner.post(f"/professor/delegations/{delegation_id}/brief")
    assert learned_brief.status_code == 200
    result = learned_brief.json()
    assert result["human_review_required"] is True
    assert result["execution_enabled"] is False
    assert result["external_actions_enabled"] is False
    assert result["brief"]["lesson_provenance"] == [proposal_id]
    assert "Owner-approved lessons" in provider.requests[-1].messages[0].content
    assert "allergen cross-contact" in provider.requests[-1].messages[0].content
    assert proposal_id in result["brief"]["text"] or "Draft plan" in result["brief"]["text"]

    # Reviewer and owner approval events remain separately persisted and attributable.
    db = sqlite3.connect(database_path)
    db.row_factory = sqlite3.Row
    decisions = db.execute(
        "SELECT decision FROM tenant_professor_memory_decisions WHERE proposal_id=?",
        (proposal_id,),
    ).fetchall()
    assert [row["decision"] for row in decisions] == ["approved"]
    review = db.execute(
        "SELECT decision FROM tenant_lesson_candidate_decisions WHERE candidate_id=?",
        (candidate_id,),
    ).fetchone()
    assert review is not None
    db.close()
