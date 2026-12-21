import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas_engine.http_identity import require_verified_principal
from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.professor_approval_ledger import initialize_owner_approval_ledger
from atlas_engine.professor_owner_approval_api import router


ISSUER = "https://issuer.example.test"
SUBJECT = "owner-a"


def principal(subject=SUBJECT, scopes=frozenset({"owner:approve"})):
    return RequestPrincipal(
        issuer=ISSUER,
        subject=subject,
        tenant_id="tenant-a",
        membership_active=True,
        scopes=frozenset(scopes),
    )


def client_for(tmp_path, monkeypatch, current=None):
    path = tmp_path / "owner-approval-api.sqlite"
    db = sqlite3.connect(path)
    initialize_owner_approval_ledger(db)
    db.close()
    monkeypatch.setenv("ATLAS_OWNER_OIDC_ISSUER", ISSUER)
    monkeypatch.setenv("ATLAS_OWNER_OIDC_SUBJECT", SUBJECT)
    app = FastAPI()
    app.state.tenant_data_path = str(path)
    selected = current or {"principal": principal()}
    app.dependency_overrides[require_verified_principal] = lambda: selected["principal"]
    app.include_router(router)
    return TestClient(app), selected


def approval_payload():
    return {
        "action_id": "github.create_draft_pr",
        "action_version": 1,
        "parameters": {"base": "main", "head": "atlas/change", "draft": True},
        "target_ref": "repository:owner/repo",
        "target_version": "commit:abc123",
        "expires_in_seconds": 300,
    }


def test_owner_can_record_and_consume_exact_approval_once(tmp_path, monkeypatch):
    client, _ = client_for(tmp_path, monkeypatch)
    created = client.post("/professor/owner-approvals", json=approval_payload())
    assert created.status_code == 201
    assert created.json()["execution_enabled"] is False
    reference = created.json()["reference"]
    consumed = client.post(
        "/professor/owner-approvals/consume",
        json={**approval_payload(), "reference": reference},
    )
    assert consumed.status_code == 200
    assert consumed.json()["status"] == "approval_consumed"
    assert consumed.json()["execution_enabled"] is False
    replay = client.post(
        "/professor/owner-approvals/consume",
        json={**approval_payload(), "reference": reference},
    )
    assert replay.status_code == 409


def test_non_owner_is_denied(tmp_path, monkeypatch):
    client, current = client_for(tmp_path, monkeypatch)
    current["principal"] = principal(subject="not-owner")
    response = client.post("/professor/owner-approvals", json=approval_payload())
    assert response.status_code == 403


def test_missing_owner_identity_configuration_fails_closed(tmp_path, monkeypatch):
    client, _ = client_for(tmp_path, monkeypatch)
    monkeypatch.delenv("ATLAS_OWNER_OIDC_SUBJECT")
    response = client.post("/professor/owner-approvals", json=approval_payload())
    assert response.status_code == 503


def test_client_cannot_add_unbound_fields(tmp_path, monkeypatch):
    client, _ = client_for(tmp_path, monkeypatch)
    response = client.post(
        "/professor/owner-approvals",
        json={**approval_payload(), "tenant_id": "tenant-b"},
    )
    assert response.status_code == 422


def test_changed_parameters_cannot_consume_approval(tmp_path, monkeypatch):
    client, _ = client_for(tmp_path, monkeypatch)
    created = client.post("/professor/owner-approvals", json=approval_payload())
    reference = created.json()["reference"]
    changed = {
        **approval_payload(),
        "reference": reference,
        "parameters": {"base": "release", "head": "atlas/change", "draft": True},
    }
    response = client.post("/professor/owner-approvals/consume", json=changed)
    assert response.status_code == 422
