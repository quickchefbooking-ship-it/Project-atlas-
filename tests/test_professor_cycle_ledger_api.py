import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas_engine.http_identity import require_verified_principal
from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.professor_cycle_ledger import initialize_professor_cycle_ledger_schema
from atlas_engine.professor_cycle_ledger_api import router


def principal(subject="owner-a", scopes=frozenset({"cycles:read", "cycles:write"})):
    return RequestPrincipal(
        issuer="https://issuer.example.test",
        subject=subject,
        tenant_id="tenant-a",
        membership_active=True,
        scopes=frozenset(scopes),
    )


def client_for(tmp_path, current=None):
    path = tmp_path / "cycle-api.sqlite"
    db = sqlite3.connect(path)
    initialize_professor_cycle_ledger_schema(db)
    db.close()
    app = FastAPI()
    app.state.tenant_data_path = str(path)
    selected = current or {"principal": principal()}
    app.dependency_overrides[require_verified_principal] = lambda: selected["principal"]
    app.include_router(router)
    return TestClient(app), selected


def post(client, key, event_type, payload):
    return client.post(
        "/professor/improvement-cycles/cycle-1/events",
        json={"event_key": key, "event_type": event_type, "payload": payload},
    )


def test_authenticated_owner_can_append_and_read_valid_lifecycle_transition(tmp_path):
    client, _ = client_for(tmp_path)
    response = post(client, "event-1", "evidence_attached", {"evidence_ref": "approved-bundle-1"})
    assert response.status_code == 201
    assert response.json()["event"]["sequence"] == 1
    assert response.json()["stage"] == "diagnose"
    assert response.json()["execution_enabled"] is False
    history = client.get("/professor/improvement-cycles/cycle-1/events")
    assert history.status_code == 200
    assert history.json()["events"][0]["payload"] == {"evidence_ref": "approved-bundle-1"}


def test_duplicate_event_key_returns_conflict_without_mutating_history(tmp_path):
    client, _ = client_for(tmp_path)
    body = {"evidence_ref": "evidence-1"}
    assert post(client, "same", "evidence_attached", body).status_code == 201
    assert post(client, "same", "evidence_attached", body).status_code == 409
    history = client.get("/professor/improvement-cycles/cycle-1/events")
    assert len(history.json()["events"]) == 1


def test_out_of_order_lifecycle_transition_is_rejected(tmp_path):
    client, _ = client_for(tmp_path)
    response = post(client, "event-1", "proposal_recorded", {"proposal_ref": "proposal-1"})
    assert response.status_code == 422
    assert client.get("/professor/improvement-cycles/cycle-1/events").json()["events"] == []


def test_missing_write_scope_is_denied(tmp_path):
    client, current = client_for(tmp_path)
    current["principal"] = principal(scopes=frozenset({"cycles:read"}))
    response = post(client, "event-1", "evidence_attached", {"evidence_ref": "e1"})
    assert response.status_code == 403


def test_missing_read_scope_is_denied(tmp_path):
    client, current = client_for(tmp_path)
    current["principal"] = principal(scopes=frozenset({"cycles:write"}))
    response = client.get("/professor/improvement-cycles/cycle-1/events")
    assert response.status_code == 403


def test_client_cannot_supply_tenant_identity_or_extra_fields(tmp_path):
    client, _ = client_for(tmp_path)
    response = client.post(
        "/professor/improvement-cycles/cycle-1/events",
        json={
            "tenant_id": "tenant-b",
            "event_key": "event-1",
            "event_type": "evidence_attached",
            "payload": {"evidence_ref": "e1"},
        },
    )
    assert response.status_code == 422


def test_unknown_event_type_and_invalid_identifier_are_rejected(tmp_path):
    client, _ = client_for(tmp_path)
    assert post(client, "event-1", "arbitrary_admin_approved", {}).status_code == 422
    assert post(client, "not allowed", "evidence_attached", {"evidence_ref": "e1"}).status_code == 422


def test_unconfigured_tenant_storage_fails_closed(tmp_path):
    client, _ = client_for(tmp_path)
    client.app.state.tenant_data_path = None
    response = client.get("/professor/improvement-cycles/cycle-1/events")
    assert response.status_code == 503
