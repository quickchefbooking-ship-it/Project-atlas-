import sqlite3

import pytest

from atlas_engine.identity_policy import AuthorizationDenied, RequestPrincipal
from atlas_engine.professor_approval_ledger import (
    ApprovalLedgerConflict,
    ApprovalLedgerError,
    TenantOwnerApprovalLedger,
    initialize_owner_approval_ledger,
)


ISSUER = "https://identity.example.test"
SUBJECT = "owner-123"


def principal(*, subject=SUBJECT, tenant="tenant-1", scopes=frozenset({"owner:approve"})):
    return RequestPrincipal(
        issuer=ISSUER, subject=subject, tenant_id=tenant,
        membership_active=True, scopes=scopes,
    )


def setup_ledger(p=None):
    db = sqlite3.connect(":memory:")
    initialize_owner_approval_ledger(db)
    return db, TenantOwnerApprovalLedger(
        db, p or principal(),
        configured_owner_issuer=ISSUER,
        configured_owner_subject=SUBJECT,
    )


def register(ledger, **overrides):
    args = {
        "action_id": "github.create_draft_pr",
        "action_version": 1,
        "parameters": {"base": "main", "head": "atlas/change", "draft": True},
        "target_ref": "repository:owner/repo",
        "target_version": "commit:abc123",
        "expires_at": 1_000_300,
        "now": 1_000_000,
    }
    args.update(overrides)
    return ledger.register(**args)


def consume(ledger, approval, **overrides):
    args = {
        "reference": approval.reference,
        "action_id": "github.create_draft_pr",
        "action_version": 1,
        "parameters": {"base": "main", "head": "atlas/change", "draft": True},
        "target_ref": "repository:owner/repo",
        "target_version": "commit:abc123",
        "now": 1_000_100,
    }
    args.update(overrides)
    return ledger.consume(**args)


def test_register_and_consume_exact_approval_once():
    db, ledger = setup_ledger()
    approval = register(ledger)
    result = consume(ledger, approval)
    assert result.reference == approval.reference
    assert result.consumed_at == 1_000_100
    with pytest.raises(ApprovalLedgerConflict):
        consume(ledger, approval)
    db.close()


@pytest.mark.parametrize("changed", [
    {"action_id": "github.merge_pr"},
    {"action_version": 2},
    {"parameters": {"base": "release", "head": "atlas/change", "draft": True}},
    {"target_ref": "repository:other/repo"},
    {"target_version": "commit:def456"},
])
def test_consume_rejects_changed_action_binding(changed):
    db, ledger = setup_ledger()
    approval = register(ledger)
    with pytest.raises(ApprovalLedgerError):
        consume(ledger, approval, **changed)
    db.close()


def test_expired_approval_cannot_be_consumed():
    db, ledger = setup_ledger()
    approval = register(ledger)
    with pytest.raises(ApprovalLedgerError):
        consume(ledger, approval, now=1_000_300)
    db.close()


def test_wrong_owner_cannot_open_ledger():
    db = sqlite3.connect(":memory:")
    initialize_owner_approval_ledger(db)
    with pytest.raises(AuthorizationDenied):
        TenantOwnerApprovalLedger(
            db, principal(subject="not-owner"),
            configured_owner_issuer=ISSUER,
            configured_owner_subject=SUBJECT,
        )
    db.close()


def test_wrong_tenant_cannot_consume_another_tenants_reference():
    db, owner_ledger = setup_ledger()
    approval = register(owner_ledger)
    other = TenantOwnerApprovalLedger(
        db, principal(tenant="tenant-2"),
        configured_owner_issuer=ISSUER,
        configured_owner_subject=SUBJECT,
    )
    with pytest.raises(ApprovalLedgerError):
        consume(other, approval)
    db.close()


def test_approval_and_consumption_rows_are_append_only():
    db, ledger = setup_ledger()
    approval = register(ledger)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "UPDATE professor_owner_approvals SET action_id='github.merge_pr' WHERE reference=?",
            (approval.reference,),
        )
    db.rollback()  # A rejected SQLite statement leaves the caller transaction open.
    consume(ledger, approval)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "DELETE FROM professor_owner_approval_consumptions WHERE reference=?",
            (approval.reference,),
        )
    db.close()


def test_repeated_registration_is_rejected():
    db, ledger = setup_ledger()
    register(ledger)
    with pytest.raises(ApprovalLedgerConflict):
        register(ledger)
    db.close()
