"""Checkpoint 3: approved lessons inform department briefs, with provenance.

Proves the learning-to-department loop end to end at the API boundary:
owner-approved trusted memory is retrieved for a delegation, injected into
the department boss brief, and reported back as lesson provenance. Pending
(unapproved) memory must never reach the brief. Execution stays disabled.
"""
import sqlite3

import pytest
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
from atlas_engine.professor_delegation_api import router
from atlas_engine.tenant_department_delegations import (
    TenantDepartmentDelegationRepository,
    initialize_department_delegation_schema,
)
from atlas_engine.tenant_professor_memory import (
    TenantProfessorMemoryRepository,
    initialize_tenant_memory_schema,
)

LESSON = {
    "proposal_id": "lesson-food-safety-1",
    "category": "lesson",
    "title": "Hot buffet safety",
    "content": (
        "For hot buffet plans always include allergen cross-contact check, "
        "hot holding above 63C, danger zone 5C to 63C, and a probe "
        "thermometer check every 2 hours."
    ),
}


def principal(scopes=None):
    return RequestPrincipal(
        "https://issuer.example", "owner-1", "tenant-a", True,
        scopes or frozenset({
            "professor:chat", "professor:delegate", "hospitality:read",
            "memory:read", "memory:propose", "memory:approve",
        }),
    )


def make_bosses():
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
            boss_id="quickchef-boss", department_id="hospitality",
            title="Head of QuickChef Operations",
            mandate="Chef onboarding, booking operations and service quality.",
            permitted_work_types=("service-report",),
        )],
        departments,
    )


class CapturingProvider:
    name = "test-local"

    def __init__(self):
        self.request = None

    def respond(self, conversation):
        self.request = conversation
        return ConversationOutput(
            text="Draft plan applying the approved lesson [lesson-food-safety-1].",
            provider="test-local", model="fake",
        )


def delegation():
    return {
        "delegation_id": "d1", "boss_id": "quickchef-boss",
        "department_id": "hospitality",
        "task": "Plan a safe hot buffet service for 50 people at a school.",
        "desired_outcome": "A reviewable service plan",
        "priority": "normal", "work_type": "service-report",
    }


def boss():
    return make_bosses().get("quickchef-boss")


def test_approved_lesson_is_injected_with_provenance():
    provider = CapturingProvider()
    brief = DepartmentBossReasoningService(provider).prepare_brief(
        boss=boss(), delegation=delegation(), approved_memory=(LESSON,),
    )
    system = provider.request.messages[0].content
    assert "Owner-approved lessons" in system
    assert "hot holding above 63C" in system
    assert brief.lesson_provenance == ("lesson-food-safety-1",)
    assert brief.memory_conflicts == ()
    assert brief.status == "draft_for_review"
    assert brief.execution_enabled is False
    assert brief.external_actions_enabled is False


def test_conflicting_lessons_are_flagged_not_silently_chosen():
    provider = CapturingProvider()
    conflicting = (
        {**LESSON, "proposal_id": "fmt-a", "title": "Format A",
         "content": "Always answer in exactly one sentence."},
        {**LESSON, "proposal_id": "fmt-b", "title": "Format B",
         "content": "Always answer in exactly five numbered steps."},
    )
    brief = DepartmentBossReasoningService(provider).prepare_brief(
        boss=boss(), delegation=delegation(), approved_memory=conflicting,
    )
    assert brief.memory_conflicts
    assert "conflict" in brief.text.casefold()
    assert brief.lesson_provenance == ("fmt-a", "fmt-b")


def test_malformed_or_unbounded_lessons_are_rejected():
    service = DepartmentBossReasoningService(CapturingProvider())
    with pytest.raises(ValueError):
        service.prepare_brief(
            boss=boss(), delegation=delegation(),
            approved_memory=({**LESSON, "content": ""},),
        )
    with pytest.raises(ValueError):
        service.prepare_brief(
            boss=boss(), delegation=delegation(),
            approved_memory=tuple(
                {**LESSON, "proposal_id": f"l{i}"} for i in range(6)
            ),
        )
    with pytest.raises(ValueError):
        service.prepare_brief(
            boss=boss(), delegation=delegation(),
            approved_memory=(LESSON, LESSON),
        )


def test_brief_endpoint_retrieves_only_owner_approved_lessons(tmp_path):
    db_path = str(tmp_path / "loop.sqlite")
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    initialize_department_delegation_schema(db)
    initialize_tenant_memory_schema(db)
    owner = principal()
    memory = TenantProfessorMemoryRepository(db, owner)
    memory.propose(
        LESSON["proposal_id"], category=LESSON["category"],
        title=LESSON["title"], content=LESSON["content"],
    )
    # A second, still-pending lesson must not reach the department.
    memory.propose(
        "lesson-pending-1", category="lesson", title="Unapproved buffet idea",
        content="Hot buffet secret pending instruction zebra.",
    )
    memory.decide(
        LESSON["proposal_id"], decision="approved",
        rationale="Owner explicitly accepts this lesson.",
    )
    repo = TenantDepartmentDelegationRepository(db, owner)
    order = make_bosses().delegate(
        principal=owner, enabled_department_ids=("hospitality",),
        department_id="hospitality",
        task="Plan a safe hot buffet service for 50 people at a school.",
        desired_outcome="A reviewable hot buffet service plan",
        priority="normal", work_type="service-report",
    )
    saved = repo.create(order)
    db.close()

    provider = CapturingProvider()
    app = FastAPI()
    app.state.tenant_data_path = db_path
    app.state.department_boss_registry = make_bosses()
    app.state.tenant_enabled_department_ids = {"tenant-a": ("hospitality",)}
    app.state.department_reasoning_service = DepartmentBossReasoningService(provider)
    app.dependency_overrides[require_verified_principal] = lambda: owner
    app.include_router(router)

    response = TestClient(app).post(
        f"/professor/delegations/{saved['delegation_id']}/brief"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "draft_for_review"
    assert body["human_review_required"] is True
    assert body["execution_enabled"] is False
    assert body["brief"]["lesson_provenance"] == ["lesson-food-safety-1"]
    assert body["brief"]["memory_conflicts"] == []
    system = provider.request.messages[0].content
    assert "hot holding above 63C" in system
    assert "zebra" not in system


def test_brief_endpoint_without_memory_scope_stays_lesson_free(tmp_path):
    db_path = str(tmp_path / "noscope.sqlite")
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    initialize_department_delegation_schema(db)
    owner = principal()
    repo = TenantDepartmentDelegationRepository(db, owner)
    order = make_bosses().delegate(
        principal=owner, enabled_department_ids=("hospitality",),
        department_id="hospitality",
        task="Plan a safe hot buffet service for 50 people at a school.",
        desired_outcome="A reviewable hot buffet service plan",
        priority="normal", work_type="service-report",
    )
    saved = repo.create(order)
    db.close()

    provider = CapturingProvider()
    app = FastAPI()
    app.state.tenant_data_path = db_path
    app.state.department_boss_registry = make_bosses()
    app.state.tenant_enabled_department_ids = {"tenant-a": ("hospitality",)}
    app.state.department_reasoning_service = DepartmentBossReasoningService(provider)
    no_memory = principal(frozenset({
        "professor:chat", "professor:delegate", "hospitality:read",
    }))
    app.dependency_overrides[require_verified_principal] = lambda: no_memory
    app.include_router(router)

    response = TestClient(app).post(
        f"/professor/delegations/{saved['delegation_id']}/brief"
    )
    assert response.status_code == 200
    assert response.json()["brief"]["lesson_provenance"] == []
    assert "Owner-approved lessons" not in provider.request.messages[0].content
