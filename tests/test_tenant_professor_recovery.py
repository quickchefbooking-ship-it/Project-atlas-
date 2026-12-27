import sqlite3

import pytest

from atlas_engine.identity_policy import AuthorizationDenied, RequestPrincipal
from atlas_engine.tenant_professor_recovery import (
    RecoveryDecisionConflict,
    RecoveryLedgerIntegrityError,
    RecoveryRequestNotFound,
    TenantProfessorRecoveryRepository,
    initialize_professor_recovery_schema,
)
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


def _db(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    initialize_professor_request_schema(db)
    initialize_professor_recovery_schema(db)
    return db


def _pending(db, principal, key="request-001"):
    repository = TenantProfessorRequestRepository(db, principal)
    request_hash = repository.canonical_hash(
        message="A request with uncertain provider outcome", conversation_id=None
    )
    repository.reserve(key=key, request_hash=request_hash)
    return request_hash


def test_recovery_inspection_and_decision_are_tenant_owner_scoped(tmp_path):
    db = _db(tmp_path / "recovery.sqlite")
    operator = _principal()
    _pending(db, operator)
    recovery = TenantProfessorRecoveryRepository(db, operator)

    before = recovery.inspect(key="request-001")
    assert before["request_status"] == "pending"
    assert before["events"] == []

    event = recovery.decide(
        key="request-001", decision="outcome_unknown",
        reason="Provider outcome cannot be independently established.",
    )
    after = recovery.inspect(key="request-001")
    assert event.decision == "outcome_unknown"
    assert after["events"][0]["operator_subject"] == "operator-a"
    assert after["events"][0]["previous_hash"] == "0" * 64
    assert len(after["events"][0]["event_hash"]) == 64
    assert after["ledger_integrity"] == "verified"
    with pytest.raises(RecoveryDecisionConflict, match="already been recorded"):
        recovery.decide(
            key="request-001", decision="abandoned",
            reason="A second contradictory decision must be rejected.",
        )
    db.close()


@pytest.mark.parametrize("principal", [
    _principal(scopes=frozenset({"professor:chat", BASE_SCOPE})),
    _principal(active=False),
])
def test_recovery_requires_active_membership_and_explicit_privileged_scope(tmp_path, principal):
    db = _db(tmp_path / "recovery-denied.sqlite")
    _pending(db, _principal())
    with pytest.raises(AuthorizationDenied):
        TenantProfessorRecoveryRepository(db, principal).inspect(key="request-001")
    with pytest.raises(AuthorizationDenied):
        TenantProfessorRecoveryRepository(db, principal).decide(
            key="request-001", decision="abandoned",
            reason="Operator reviewed the evidence and chose to abandon.",
        )
    db.close()


def test_recovery_cannot_inspect_another_owner_or_tenant_request(tmp_path):
    db = _db(tmp_path / "recovery-isolation.sqlite")
    owner = _principal()
    _pending(db, owner)
    for outsider in (_principal(subject="operator-b"), _principal(tenant="tenant-b")):
        with pytest.raises(RecoveryRequestNotFound):
            TenantProfessorRecoveryRepository(db, outsider).inspect(key="request-001")
        with pytest.raises(RecoveryRequestNotFound):
            TenantProfessorRecoveryRepository(db, outsider).decide(
                key="request-001", decision="outcome_unknown",
                reason="This operator cannot see the other owner's request.",
            )
    db.close()


def test_recovery_rejects_invalid_decision_and_missing_reason(tmp_path):
    db = _db(tmp_path / "recovery-input.sqlite")
    principal = _principal()
    _pending(db, principal)
    repository = TenantProfessorRecoveryRepository(db, principal)
    with pytest.raises(ValueError):
        repository.decide(key="request-001", decision="retry", reason="Not permitted.")
    with pytest.raises(ValueError):
        repository.decide(key="request-001", decision="abandoned", reason="Too short")
    db.close()



def test_recovery_rejects_unhashable_decision_values(tmp_path):
    db = _db(tmp_path / "recovery-unhashable.sqlite")
    principal = _principal()
    _pending(db, principal)
    repository = TenantProfessorRecoveryRepository(db, principal)
    with pytest.raises(ValueError, match="Unsupported recovery decision"):
        repository.decide(
            key="request-001", decision=["abandoned"],
            reason="An untrusted non-string decision must be rejected safely.",
        )
    db.close()


def test_recovery_events_are_append_only_at_database_layer(tmp_path):
    db = _db(tmp_path / "recovery-immutable.sqlite")
    principal = _principal()
    _pending(db, principal)
    event = TenantProfessorRecoveryRepository(db, principal).decide(
        key="request-001", decision="abandoned",
        reason="Operator explicitly abandoned this unresolved request.",
    )
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute(
            "UPDATE tenant_professor_recovery_events SET reason='tampered' WHERE event_id=?",
            (event.event_id,),
        )
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute(
            "DELETE FROM tenant_professor_recovery_events WHERE event_id=?",
            (event.event_id,),
        )
    db.close()


def test_recovery_decision_does_not_change_request_or_trigger_retry(tmp_path):
    db = _db(tmp_path / "recovery-no-retry.sqlite")
    principal = _principal()
    original_hash = _pending(db, principal)
    repository = TenantProfessorRecoveryRepository(db, principal)
    repository.decide(
        key="request-001", decision="outcome_unknown",
        reason="Provider outcome remains unknown after operator review.",
    )
    request = db.execute(
        """SELECT request_sha256,status,response_json FROM tenant_professor_requests
           WHERE tenant_id='tenant-a' AND idempotency_key='request-001'"""
    ).fetchone()
    assert tuple(request) == (original_hash, "pending", None)
    assert db.execute("SELECT COUNT(*) FROM tenant_professor_recovery_events").fetchone()[0] == 1
    db.close()


def test_completed_request_cannot_be_reconciled_as_pending(tmp_path):
    db = _db(tmp_path / "recovery-completed.sqlite")
    principal = _principal()
    request_hash = _pending(db, principal)
    TenantProfessorRequestRepository(db, principal).complete(
        key="request-001", request_hash=request_hash, response={"ok": True}
    )
    with pytest.raises(RecoveryDecisionConflict):
        TenantProfessorRecoveryRepository(db, principal).decide(
            key="request-001", decision="abandoned",
            reason="This request is already completed and cannot be abandoned.",
        )
    db.close()


def test_recovery_inspection_detects_hash_chain_tampering(tmp_path):
    db = _db(tmp_path / "recovery-tamper.sqlite")
    principal = _principal()
    _pending(db, principal)
    repository = TenantProfessorRecoveryRepository(db, principal)
    repository.decide(
        key="request-001", decision="outcome_unknown",
        reason="Provider outcome cannot be independently established.",
    )
    db.execute("DROP TRIGGER professor_recovery_no_update")
    db.execute(
        "UPDATE tenant_professor_recovery_events SET reason=? WHERE idempotency_key=?",
        ("A tampered event reason with sufficient length.", "request-001"),
    )
    db.commit()
    with pytest.raises(RecoveryLedgerIntegrityError):
        repository.inspect(key="request-001")
    db.close()
