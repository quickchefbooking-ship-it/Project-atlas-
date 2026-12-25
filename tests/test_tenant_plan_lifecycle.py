import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas_engine.capability_registry import CapabilityDefinition, CapabilityRegistry
from atlas_engine.http_identity import require_verified_principal
from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.plan_contract import PlanState, PlanStep, ProfessorPlan, RiskClass
from atlas_engine.tenant_plan_lifecycle import router
from atlas_engine.tenant_plan_repository import TenantPlanRepository, initialize_tenant_plan_schema

ISSUER = "https://issuer.example.test"


def principal():
    return RequestPrincipal(
        issuer=ISSUER,
        subject="owner-a",
        tenant_id="tenant-a",
        membership_active=True,
        scopes=frozenset({"plans:read", "plans:write", "reports:publish"}),
    )


def registry():
    return CapabilityRegistry([
        CapabilityDefinition(
            name="reports.publish",
            version="1",
            risk_class="external_write",
            input_schema={"type": "object", "properties": {}, "additionalProperties": False},
            output_schema={"type": "object", "properties": {}, "additionalProperties": False},
            required_scopes=("reports:publish",),
            side_effects=True,
            approval_required=True,
        ),
    ])


def client_for(tmp_path):
    path = tmp_path / "tenant-plan-lifecycle.sqlite"
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    initialize_tenant_plan_schema(db)
    db.close()
    app = FastAPI()
    app.state.tenant_data_path = str(path)
    app.state.tenant_capability_registry = registry()
    app.dependency_overrides[require_verified_principal] = principal
    app.include_router(router)
    return TestClient(app), path


def test_external_plan_can_enter_owner_review_only_after_policy_preview(tmp_path):
    client, path = client_for(tmp_path)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    repo = TenantPlanRepository(db, principal())
    plan = ProfessorPlan(
        "external-plan",
        "Publish an approved report",
        ("The report is reviewed before publication",),
        (PlanStep(
            "publish", "reports.publish", "Publish report",
            RiskClass.EXTERNAL_SIDE_EFFECT,
            required_scopes=("reports:publish",),
            capability_version="1",
        ),),
    )
    repo.create(plan)
    db.close()

    response = client.post("/professor/tenant/plans/external-plan/request-approval")
    assert response.status_code == 200
    assert response.json()["status"] == "awaiting_owner_approval"
    assert response.json()["execution_enabled"] is False

    db = sqlite3.connect(path)
    state = db.execute(
        "SELECT state FROM tenant_professor_plans WHERE tenant_id=? AND plan_id=?",
        ("tenant-a", "external-plan"),
    ).fetchone()[0]
    assert state == PlanState.AWAITING_APPROVAL.value
    db.close()


def test_missing_capability_keeps_plan_in_draft(tmp_path):
    client, path = client_for(tmp_path)
    app = client.app
    app.state.tenant_capability_registry = CapabilityRegistry()
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    repo = TenantPlanRepository(db, principal())
    plan = ProfessorPlan(
        "blocked-plan",
        "Publish with unavailable capability",
        ("Capability must be installed",),
        (PlanStep(
            "publish", "reports.missing", "Publish report",
            RiskClass.EXTERNAL_SIDE_EFFECT,
            required_scopes=("reports:publish",),
        ),),
    )
    repo.create(plan)
    db.close()

    response = client.post("/professor/tenant/plans/blocked-plan/request-approval")
    assert response.status_code == 200
    assert response.json()["status"] == "blocked"
    assert response.json()["execution_enabled"] is False

    db = sqlite3.connect(path)
    state = db.execute(
        "SELECT state FROM tenant_professor_plans WHERE tenant_id=? AND plan_id=?",
        ("tenant-a", "blocked-plan"),
    ).fetchone()[0]
    assert state == PlanState.DRAFT.value
    db.close()
