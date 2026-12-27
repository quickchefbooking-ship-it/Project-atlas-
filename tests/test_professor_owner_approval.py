import pytest

from atlas_engine.identity_policy import AuthorizationDenied, RequestPrincipal
from atlas_engine.professor_owner_approval import (
    OwnerApprovalError,
    create_owner_approval_reference,
)


OWNER_ISSUER = "https://identity.example.test"
OWNER_SUBJECT = "owner-123"


def principal(*, issuer=OWNER_ISSUER, subject=OWNER_SUBJECT,
              scopes=frozenset({"owner:approve"}), active=True):
    return RequestPrincipal(
        issuer=issuer,
        subject=subject,
        tenant_id="tenant-1",
        membership_active=active,
        scopes=scopes,
    )


def approve(**overrides):
    args = {
        "principal": principal(),
        "configured_owner_issuer": OWNER_ISSUER,
        "configured_owner_subject": OWNER_SUBJECT,
        "action_id": "github.create_draft_pr",
        "action_version": 1,
        "parameters": {"base": "main", "head": "atlas/change", "draft": True},
        "target_ref": "repository:quickchefbooking-ship-it/Project-atlas-",
        "target_version": "commit:abc123",
        "expires_at": 1_000_300,
        "now": 1_000_000,
    }
    args.update(overrides)
    return create_owner_approval_reference(**args)


def test_reference_is_deterministic_for_same_exact_request():
    first = approve()
    second = approve()
    assert first == second
    assert first.reference.startswith("professor-owner-approval:v1:")
    assert len(first.reference.rsplit(":", 1)[1]) == 64


def test_parameter_order_does_not_change_canonical_reference():
    first = approve(parameters={"base": "main", "head": "atlas/change", "draft": True})
    second = approve(parameters={"draft": True, "head": "atlas/change", "base": "main"})
    assert first.reference == second.reference


@pytest.mark.parametrize("changed", [
    {"action_id": "github.merge_pr"},
    {"action_version": 2},
    {"parameters": {"base": "release", "head": "atlas/change", "draft": True}},
    {"target_ref": "repository:another/repo"},
    {"target_version": "commit:def456"},
    {"expires_at": 1_000_301},
])
def test_reference_changes_when_any_protected_binding_changes(changed):
    assert approve().reference != approve(**changed).reference


def test_non_owner_cannot_create_reference_even_with_scope():
    with pytest.raises(AuthorizationDenied):
        approve(principal=principal(subject="different-user"))


def test_wrong_issuer_cannot_create_reference():
    with pytest.raises(AuthorizationDenied):
        approve(principal=principal(issuer="https://untrusted.example.test"))


def test_owner_scope_is_required():
    with pytest.raises(AuthorizationDenied):
        approve(principal=principal(scopes=frozenset({"cycles:write"})))


def test_inactive_owner_membership_is_denied():
    with pytest.raises(AuthorizationDenied):
        approve(principal=principal(active=False))


@pytest.mark.parametrize("expires_at", [1_000_000, 1_000_901, 999_999])
def test_expired_or_overlong_approval_window_is_rejected(expires_at):
    with pytest.raises(OwnerApprovalError):
        approve(expires_at=expires_at)


def test_invalid_action_version_and_target_are_rejected():
    with pytest.raises(OwnerApprovalError):
        approve(action_version=True)
    with pytest.raises(OwnerApprovalError):
        approve(target_version=" ")


def test_non_json_and_non_finite_parameters_are_rejected():
    with pytest.raises(OwnerApprovalError):
        approve(parameters={"not_json": object()})
    with pytest.raises(OwnerApprovalError):
        approve(parameters={"not_finite": float("nan")})


def test_oversized_parameters_are_rejected():
    with pytest.raises(OwnerApprovalError):
        approve(parameters={"payload": "x" * 17_000})
