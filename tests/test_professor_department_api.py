from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas_engine.capability_registry import CapabilityRegistry
from atlas_engine.department_leadership import build_default_department_boss_registry
from atlas_engine.department_registry import build_default_department_registry
from atlas_engine.http_identity import require_verified_principal
from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.professor_department_api import router


def make_client(scopes=frozenset({"professor:chat"})):
    app = FastAPI()
    capabilities = CapabilityRegistry()
    departments = build_default_department_registry(capabilities)
    app.state.department_registry = departments
    app.state.department_boss_registry = build_default_department_boss_registry(departments)
    principal = RequestPrincipal("issuer", "owner", "tenant-a", True, scopes)
    app.dependency_overrides[require_verified_principal] = lambda: principal
    app.include_router(router)
    return TestClient(app)


def test_department_directory_lists_eight_bosses_as_not_provisioned():
    client = make_client()
    response = client.get("/professor/departments")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 8
    assert body["execution_enabled"] is False
    assert body["external_actions_enabled"] is False
    assert {item["boss"]["reports_to"] for item in body["departments"]} == {"professor"}
    assert all(item["tenant_enablement"] == "not_provisioned" for item in body["departments"])
    assert all(item["lifecycle_state"] == "planned" for item in body["departments"])


def test_department_directory_requires_professor_chat_scope():
    response = make_client(frozenset()).get("/professor/departments")
    assert response.status_code == 403


def test_department_directory_fails_closed_when_registry_missing():
    app = FastAPI()
    app.state.department_registry = None
    app.state.department_boss_registry = None
    app.dependency_overrides[require_verified_principal] = lambda: RequestPrincipal(
        "issuer", "owner", "tenant-a", True, frozenset({"professor:chat"})
    )
    app.include_router(router)
    response = TestClient(app).get("/professor/departments")
    assert response.status_code == 503
