import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas_engine.http_identity import require_verified_principal
from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.professor_recovery_api import router
from atlas_engine.tenant_professor_recovery import initialize_professor_recovery_schema
from atlas_engine.tenant_professor_requests import (
    TenantProfessorRequestRepository,
    initialize_professor_request_schema,
)

SCOPE = "professor:requests:reconcile"
BASE_SCOPE = "conversations:write"


def _principal(subject="operator-a", tenant="tenant-a", scopes=frozenset({SCOPE, BASE_SCOPE}), active=True):
    return RequestPrincipal(
        "https://issuer.example.test", subject, tenant, active, scopes
    )


def _client(tmp_path, principal):
    path = tmp_path / "recovery-api.sqlite"
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    initialize_professor_request_schema(db)
    initialize_professor_recovery_schema(db)
    db.close()
    app = FastAPI()
    app.state.tenant_data_path = str(path)
    app.dependency_overrides[require_verified_principal] = lambda: principal
    app.include_router(router)
    return TestClient(app), path


def _reserve(path, principal, key="api-request-001"):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    repository = TenantProfessorRequestRepository(db, principal)
    request_hash = repository.canonical_hash(
        message="A pending request with uncertain outcome", conversation_id=None
    )
    repository.reserve(key=key, request_hash=request_hash)
    db.close()


def test_recovery_api_requires_privileged_scope(tmp_path):
    client, path = _client(
        tmp_path, _principal(scopes=frozenset({"professor:chat", BASE_SCOPE}))
    )
    _reserve(path, _principal())
    response = client.get("/professor/requests/api-request-001/recovery")
    assert response.status_code == 403


def test_recovery_api_inspect_and_decide_records_verified_operator(tmp_path):
    principal = _principal()
    client, path = _client(tmp_path, principal)
    _reserve(path, principal)

    inspected = client.get("/professor/requests/api-request-001/recovery")
    assert inspected.status_code == 200
    assert inspected.json()["request_status"] == "pending"

    decided = client.post(
        "/professor/requests/api-request-001/recovery",
        json={
            "decision": "outcome_unknown",
            "reason": "The provider outcome cannot be independently established.",
        },
    )
    assert decided.status_code == 200
    assert decided.json()["operator_subject"] == "operator-a"
    assert decided.json()["execution_enabled"] is False


def test_recovery_api_rejects_client_supplied_operator_or_tenant_fields(tmp_path):
    principal = _principal()
    client, path = _client(tmp_path, principal)
    _reserve(path, principal)
    response = client.post(
        "/professor/requests/api-request-001/recovery",
        json={
            "decision": "abandoned",
            "reason": "Operator explicitly reviewed and abandoned this request.",
            "operator_subject": "attacker",
            "tenant_id": "tenant-b",
        },
    )
    assert response.status_code == 422


def test_recovery_api_hides_other_owner_requests(tmp_path):
    principal = _principal()
    client, path = _client(tmp_path, principal)
    _reserve(path, principal)
    other = _principal(subject="operator-b")
    other_client, _ = _client(tmp_path, other)
    response = other_client.get("/professor/requests/api-request-001/recovery")
    assert response.status_code == 404


def test_recovery_api_does_not_retry_or_change_request_state(tmp_path):
    principal = _principal()
    client, path = _client(tmp_path, principal)
    _reserve(path, principal)
    response = client.post(
        "/professor/requests/api-request-001/recovery",
        json={
            "decision": "abandoned",
            "reason": "Operator explicitly reviewed and abandoned this request.",
        },
    )
    assert response.status_code == 200
    db = sqlite3.connect(path)
    row = db.execute(
        "SELECT status,response_json FROM tenant_professor_requests WHERE idempotency_key=?",
        ("api-request-001",),
    ).fetchone()
    db.close()
    assert row == ("pending", None)
