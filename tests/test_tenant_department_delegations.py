import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas_engine.capability_registry import CapabilityRegistry
from atlas_engine.department_leadership import (
    DepartmentBossDefinition,
    DepartmentBossRegistry,
)
from atlas_engine.department_registry import DepartmentDefinition, DepartmentRegistry
from atlas_engine.http_identity import require_verified_principal
from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.professor_delegation_api import router
from atlas_engine.tenant_department_delegations import (
    TenantDepartmentDelegationRepository,
    initialize_department_delegation_schema,
)


def principal(tenant="tenant-a"):
    return RequestPrincipal(
        "https://issuer.example", "owner-1", tenant, True,
        frozenset({"professor:chat", "professor:delegate", "professor:report", "trading:read"}),
    )


def make_bosses():
    departments = DepartmentRegistry(
        [DepartmentDefinition(
            module_id="trading", display_name="Trading",
            owner="Trading", lifecycle_state="active",
            required_scopes=("trading:read",),
        )],
        CapabilityRegistry(),
    )
    bosses = DepartmentBossRegistry(
        [DepartmentBossDefinition(
            boss_id="trading-boss", department_id="trading",
            title="Head of Trading", mandate="Research and paper trading only.",
            permitted_work_types=("market-research", "paper-trading"),
        )],
        departments,
    )
    return bosses


def test_delegation_repository_persists_proposals_and_is_tenant_scoped():
    db = sqlite3.connect(":memory:")
    initialize_department_delegation_schema(db)
    repo = TenantDepartmentDelegationRepository(db, principal())
    order = make_bosses().delegate(
        principal=principal(), enabled_department_ids=("trading",),
        department_id="trading", task="Review BTC market structure",
        desired_outcome="Produce a sourced paper-trading research note",
        priority="normal", work_type="market-research",
    )
    saved = repo.create(order)
    assert saved["status"] == "proposed"
    assert saved["execution_authorized"] is False
    assert saved["external_actions_authorized"] is False
    assert repo.get(saved["delegation_id"])["task"] == "Review BTC market structure"
    assert len(repo.list()) == 1

    other_tenant = TenantDepartmentDelegationRepository(db, principal("tenant-b"))
    assert other_tenant.list() == ()
    with pytest.raises(Exception):
        other_tenant.get(saved["delegation_id"])


def test_delegation_proposals_are_append_only():
    db = sqlite3.connect(":memory:")
    initialize_department_delegation_schema(db)
    with db:
        db.execute("""
          INSERT INTO tenant_department_delegations
            (tenant_id,delegation_id,boss_id,department_id,task,desired_outcome,
             priority,work_type,status,created_by_issuer,created_by_subject)
          VALUES('tenant-a','d1','trading-boss','trading','t','o','normal',
                 'market-research','proposed','issuer','subject')
        """)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE tenant_department_delegations SET task='changed' WHERE delegation_id='d1'")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("DELETE FROM tenant_department_delegations WHERE delegation_id='d1'")


def test_delegation_api_uses_server_tenant_enablement_and_persists(tmp_path):
    db_path = str(tmp_path / "tenant.sqlite")
    db = sqlite3.connect(db_path)
    initialize_department_delegation_schema(db)
    db.close()

    app = FastAPI()
    app.state.tenant_data_path = db_path
    app.state.department_boss_registry = make_bosses()
    app.state.tenant_enabled_department_ids = {"tenant-a": ("trading",)}
    app.dependency_overrides[require_verified_principal] = lambda: principal()
    app.include_router(router)
    client = TestClient(app)

    response = client.post("/professor/delegations", json={
        "department_id": "trading",
        "task": "Review BTC market structure",
        "desired_outcome": "Produce a sourced paper-trading research note",
        "priority": "normal",
        "work_type": "market-research",
    })
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "proposed"
    assert body["execution_enabled"] is False
    assert body["external_actions_enabled"] is False

    listed = client.get("/professor/delegations")
    assert listed.status_code == 200
    assert listed.json()["count"] == 1


def test_delegation_api_denies_department_not_enabled_for_tenant(tmp_path):
    db_path = str(tmp_path / "tenant.sqlite")
    app = FastAPI()
    app.state.tenant_data_path = db_path
    app.state.department_boss_registry = make_bosses()
    app.state.tenant_enabled_department_ids = {"tenant-a": ()}
    app.dependency_overrides[require_verified_principal] = lambda: principal()
    app.include_router(router)
    response = TestClient(app).post("/professor/delegations", json={
        "department_id": "trading",
        "task": "Review BTC market structure",
        "desired_outcome": "Produce a research note",
        "work_type": "market-research",
    })
    assert response.status_code == 403


def test_delegation_api_rejects_client_supplied_tenant_fields(tmp_path):
    app = FastAPI()
    app.state.tenant_data_path = str(tmp_path / "tenant.sqlite")
    app.state.department_boss_registry = make_bosses()
    app.state.tenant_enabled_department_ids = {"tenant-a": ("trading",)}
    app.dependency_overrides[require_verified_principal] = lambda: principal()
    app.include_router(router)
    response = TestClient(app).post("/professor/delegations", json={
        "tenant_id": "tenant-b",
        "department_id": "trading",
        "task": "Review",
        "desired_outcome": "Report",
        "work_type": "market-research",
    })
    assert response.status_code == 422



def test_department_brief_endpoint_uses_configured_provider_and_stays_review_only(tmp_path):
    from atlas_engine.conversation_contract import ConversationOutput
    from atlas_engine.department_reasoning import DepartmentBossReasoningService

    class FakeProvider:
        name = "test-local"

        def respond(self, conversation):
            return ConversationOutput(
                text="Draft: validate evidence and report uncertainties.",
                provider="test-local",
                model="fake",
            )

    db_path = str(tmp_path / "brief.sqlite")
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    repo = TenantDepartmentDelegationRepository(db, principal())
    order = make_bosses().delegate(
        principal=principal(), enabled_department_ids=("trading",),
        department_id="trading", task="Review BTC market structure",
        desired_outcome="Produce a sourced paper-trading research note",
        priority="normal", work_type="market-research",
    )
    saved = repo.create(order)
    db.close()

    app = FastAPI()
    app.state.tenant_data_path = db_path
    app.state.department_boss_registry = make_bosses()
    app.state.tenant_enabled_department_ids = {"tenant-a": ("trading",)}
    app.state.department_reasoning_service = DepartmentBossReasoningService(FakeProvider())
    app.dependency_overrides[require_verified_principal] = lambda: principal()
    app.include_router(router)

    response = TestClient(app).post(
        f"/professor/delegations/{saved['delegation_id']}/brief"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "draft_for_review"
    assert body["human_review_required"] is True
    assert body["execution_enabled"] is False
    assert body["external_actions_enabled"] is False



def test_department_report_api_records_immutable_progress(tmp_path):
    db_path = str(tmp_path / "report-api.sqlite")
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    repo = TenantDepartmentDelegationRepository(db, principal())
    order = make_bosses().delegate(
        principal=principal(), enabled_department_ids=("trading",),
        department_id="trading", task="Review BTC market structure",
        desired_outcome="Produce a sourced paper-trading research note",
        priority="normal", work_type="market-research",
    )
    saved = repo.create(order)
    db.close()

    app = FastAPI()
    app.state.tenant_data_path = db_path
    app.state.department_boss_registry = make_bosses()
    app.state.tenant_enabled_department_ids = {"tenant-a": ("trading",)}
    app.dependency_overrides[require_verified_principal] = lambda: principal()
    app.include_router(router)
    client = TestClient(app)

    response = client.post(
        f"/professor/delegations/{saved['delegation_id']}/reports",
        json={
            "state": "in_progress",
            "progress_percent": 35,
            "summary": "Reviewed the initial market data and recorded open questions.",
            "evidence_refs": ["dataset:sample-001"],
            "blockers": [],
            "recommendations": ["Verify the candle source before analysis."],
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["report"]["boss_id"] == "trading-boss"
    assert body["report"]["progress_percent"] == 35
    assert body["execution_enabled"] is False

    listed = client.get(f"/professor/delegations/{saved['delegation_id']}/reports")
    assert listed.status_code == 200
    assert listed.json()["count"] == 1



def test_recent_department_report_feed_is_tenant_scoped_and_bounded(tmp_path):
    db_path = str(tmp_path / "recent-report-feed.sqlite")
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    repo = TenantDepartmentDelegationRepository(db, principal())
    order = make_bosses().delegate(
        principal=principal(), enabled_department_ids=("trading",),
        department_id="trading", task="Review BTC market structure",
        desired_outcome="Produce a sourced paper-trading research note",
        priority="normal", work_type="market-research",
    )
    saved = repo.create(order)
    from atlas_engine.department_reporting import (
        DepartmentProgressReport, TenantDepartmentReportRepository,
    )
    reports = TenantDepartmentReportRepository(db, principal())
    reports.create(DepartmentProgressReport(
        delegation_id=saved["delegation_id"], state="in_progress",
        progress_percent=20, summary="Initial review complete.",
    ))
    db.close()

    app = FastAPI()
    app.state.tenant_data_path = db_path
    app.state.department_boss_registry = make_bosses()
    app.state.tenant_enabled_department_ids = {"tenant-a": ("trading",)}
    app.dependency_overrides[require_verified_principal] = lambda: principal()
    app.include_router(router)
    response = TestClient(app).get("/professor/reports?limit=10")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 1
    assert body["reports"][0]["delegation_id"] == saved["delegation_id"]
    assert body["execution_enabled"] is False
