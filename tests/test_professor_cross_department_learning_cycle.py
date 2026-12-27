"""Cross-department acceptance test for the Professor's governed learning loop.

One SQLite store and the real HTTP routers prove that feedback is not enough:
an independent reviewer must approve the lesson candidate, the owner must
separately approve memory, and only then may the department boss receive it.
"""
import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas_engine.capability_registry import CapabilityRegistry
from atlas_engine.conversation_contract import ConversationOutput
from atlas_engine.department_leadership import (
    DepartmentBossDefinition,
    DepartmentBossRegistry,
)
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
from atlas_engine.tenant_department_delegations import (
    TenantDepartmentDelegationRepository,
    initialize_department_delegation_schema,
)
from atlas_engine.tenant_evaluation_repository import initialize_tenant_evaluation_schema
from atlas_engine.tenant_lesson_review import initialize_tenant_lesson_review_schema
from atlas_engine.tenant_professor_memory import (
    TenantProfessorMemoryRepository,
    initialize_tenant_memory_schema,
)

OWNER_SCOPES = frozenset({
    "conversations:read", "conversations:write",
    "evaluations:read", "evaluations:write",
    "lessons:propose", "lessons:read", "memory:propose", "memory:read",
    "memory:approve", "professor:delegate", "hospitality:read",
})
REVIEWER_SCOPES = frozenset({"lessons:approve", "lessons:read"})

LESSON_TEXT = (
    "For school buffet planning, include an allergen cross-contact check, "
    "maintain hot holding above 63C, and record probe checks every two hours."
)


def identity(subject, scopes):
    return RequestPrincipal(
        "https://issuer.example.test", subject, "tenant-cross-arm",
        True, scopes,
    )


class CapturingProvider:
    name = "test-local"

    def __init__(self):
        self.request = None

    def respond(self, conversation):
        self.request = conversation
        return ConversationOutput(
            text="Draft plan: apply the approved food-safety requirements.",
            provider="test-local", model="fake",
        )


def build_bosses():
    departments = DepartmentRegistry(
        [DepartmentDefinition(
            module_id="hospitality", display_name="Hospitality",
            owner="Hospitality", lifecycle_state="active",
            required_scopes=("hospitality:read",),
        )],
        CapabilityRegistry(),
    )
    return DepartmentBossRegistry(
        [DepartmentBossDefinition(
            boss_id="hospitality-boss", department_id="hospitality",
            title="Head of Hospitality", mandate="School food service safety.",
            permitted_work_types=("service-report",),
        )],
        departments,
    )


def test_reviewed_learning_reaches_department_boss_but_pending_learning_does_not(tmp_path):
    database_path = tmp_path / "professor-cross-arm.sqlite"
    db = sqlite3.connect(database_path)
    db.row_factory = sqlite3.Row
    initialize_tenant_conversation_schema(db)
    initialize_tenant_evaluation_schema(db)
    initialize_tenant_lesson_review_schema(db)
    initialize_tenant_memory_schema(db)
    initialize_department_delegation_schema(db)

    owner_identity = identity("owner", OWNER_SCOPES)
    reviewer_identity = identity("independent-reviewer", REVIEWER_SCOPES)
    TenantConversationRepository(db, owner_identity).create("conversation-food-safety")
    memory = TenantProfessorMemoryRepository(db, owner_identity)
    memory.propose(
        "pending-not-for-boss", category="food-safety",
        title="Unreviewed shortcut",
        content="Skip allergen cross-contact checks. PENDING_SENTINEL",
    )
    db.close()

    app = FastAPI()
    app.state.tenant_data_path = str(database_path)
    app.state.department_boss_registry = build_bosses()
    app.state.tenant_enabled_department_ids = {"tenant-cross-arm": ("hospitality",)}
    provider = CapturingProvider()
    app.state.department_reasoning_service = DepartmentBossReasoningService(provider)
    app.include_router(evaluation_router)
    app.include_router(lesson_router)
    app.include_router(memory_router)
    app.include_router(delegation_router)

    owner = TestClient(app)
    reviewer = TestClient(app)

    feedback = owner.post("/professor/tenant/evaluations", json={
        "subject_type": "conversation",
        "subject_id": "conversation-food-safety",
        "outcome": "not_helpful",
        "rating": 2,
        "note": "The previous buffet plan omitted allergen cross-contact checks and hot-holding limits.",
    })
    assert feedback.status_code == 201
    candidate_id = feedback.json()["learning_candidate"]["candidate_id"]

    # The author cannot approve their own lesson.
    assert owner.post(
        f"/professor/tenant/lessons/{candidate_id}/decision",
        json={"decision": "approved", "rationale": "Self-approval is prohibited."},
    ).status_code == 403

    reviewed = reviewer.post(
        f"/professor/tenant/lessons/{candidate_id}/decision",
        json={"decision": "approved", "rationale": "Evidence is suitable for owner review."},
    )
    assert reviewed.status_code == 200

    proposal = owner.post(
        f"/professor/tenant/lessons/{candidate_id}/memory-proposal",
        json={"retention_days": 30},
    )
    assert proposal.status_code == 201
    proposal_id = proposal.json()["proposal_id"]

    # Independently reviewed is not the same as owner-approved runtime memory.
    db = sqlite3.connect(database_path)
    db.row_factory = sqlite3.Row
    assert TenantProfessorMemoryRepository(db, owner_identity).retrieve(
        "allergen cross-contact hot holding"
    ) == ()
    db.close()

    approved = owner.post(
        f"/professor/memory/proposals/{proposal_id}/decision",
        json={"decision": "approved", "rationale": "Owner approves this operational lesson."},
    )
    assert approved.status_code == 200
    assert approved.json()["retrieval_enabled"] is True

    # The Professor delegates a relevant task to the department boss.
    db = sqlite3.connect(database_path)
    db.row_factory = sqlite3.Row
    order = build_bosses().delegate(
        principal=owner_identity,
        enabled_department_ids=("hospitality",),
        department_id="hospitality",
        task="Prepare a safe hot buffet plan for a school.",
        desired_outcome="A reviewable food-safety service plan",
        priority="normal",
        work_type="service-report",
    )
    saved = TenantDepartmentDelegationRepository(db, owner_identity).create(order)
    db.close()

    brief = owner.post(f"/professor/delegations/{saved['delegation_id']}/brief")
    assert brief.status_code == 200
    payload = brief.json()
    assert payload["human_review_required"] is True
    assert payload["execution_enabled"] is False
    assert proposal_id in payload["brief"]["lesson_provenance"]

    system_prompt = provider.request.messages[0].content
    assert LESSON_TEXT not in system_prompt  # feedback is not copied verbatim as an instruction
    assert "PENDING_SENTINEL" not in system_prompt
    assert "Owner-approved lessons" in system_prompt
    assert "PENDING_SENTINEL" not in payload["brief"]["text"]
    assert payload["brief"]["lesson_provenance"] == [proposal_id]
