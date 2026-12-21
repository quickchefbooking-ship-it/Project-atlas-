"""Exact-action owner approval references for THE PROFESSOR.

This module creates a canonical, identity-bound reference for an approval
request. It does not itself persist, consume, or authorize an action. The
calling API must append the reference to the tenant-scoped immutable ledger,
enforce one-time use, and keep execution disabled until that integration is
independently reviewed.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any

from .identity_policy import AuthorizationDenied, RequestPrincipal


_ACTION_ID = re.compile(r"^[a-z][a-z0-9_.:-]{1,127}$")
_MAX_PARAMETERS_BYTES = 16_384
_MAX_APPROVAL_TTL_SECONDS = 15 * 60


class OwnerApprovalError(ValueError):
    """An owner approval request is malformed, expired, or out of policy."""


@dataclass(frozen=True)
class OwnerApprovalReference:
    """Immutable digest binding owner, action, parameters and target version."""

    reference: str
    action_id: str
    action_version: int
    target_ref: str
    target_version: str
    expires_at: int


def create_owner_approval_reference(
    principal: RequestPrincipal,
    *,
    configured_owner_issuer: str,
    configured_owner_subject: str,
    action_id: str,
    action_version: int,
    parameters: dict[str, Any],
    target_ref: str,
    target_version: str,
    expires_at: int,
    now: int,
) -> OwnerApprovalReference:
    """Create a reference only for the configured, authenticated owner.

    The owner identity must come from trusted server configuration; the
    principal must come from verified server-side authentication. The
    approval scope is necessary but never sufficient on its own.
    """
    if not isinstance(principal, RequestPrincipal):
        raise AuthorizationDenied("Verified owner identity required.")
    if not principal.membership_active:
        raise AuthorizationDenied("Active owner membership required.")
    if (
        not isinstance(configured_owner_issuer, str)
        or not configured_owner_issuer.strip()
        or not isinstance(configured_owner_subject, str)
        or not configured_owner_subject.strip()
    ):
        raise OwnerApprovalError("Configured owner identity is unavailable.")
    if (
        principal.issuer != configured_owner_issuer
        or principal.subject != configured_owner_subject
    ):
        raise AuthorizationDenied("Only the configured project owner may approve protected actions.")
    if "owner:approve" not in principal.scopes:
        raise AuthorizationDenied("Owner approval capability is missing.")

    if not isinstance(action_id, str) or not _ACTION_ID.fullmatch(action_id):
        raise OwnerApprovalError("Invalid protected action identifier.")
    if type(action_version) is not int or action_version < 1:
        raise OwnerApprovalError("Action version must be a positive integer.")
    if not isinstance(target_ref, str) or not target_ref.strip() or len(target_ref) > 512:
        raise OwnerApprovalError("A bounded target reference is required.")
    if not isinstance(target_version, str) or not target_version.strip() or len(target_version) > 256:
        raise OwnerApprovalError("A bounded target version is required.")
    if type(now) is not int or now < 0 or type(expires_at) is not int:
        raise OwnerApprovalError("Approval timestamps must be integer Unix timestamps.")
    if expires_at <= now or expires_at - now > _MAX_APPROVAL_TTL_SECONDS:
        raise OwnerApprovalError("Approval must expire within 15 minutes.")

    if not isinstance(parameters, dict):
        raise OwnerApprovalError("Exact action parameters must be a JSON object.")
    try:
        canonical_parameters = json.dumps(
            parameters,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError):
        raise OwnerApprovalError("Action parameters must contain finite JSON-safe values.") from None
    if len(canonical_parameters.encode("utf-8")) > _MAX_PARAMETERS_BYTES:
        raise OwnerApprovalError("Action parameters exceed the 16 KiB limit.")

    owner_fingerprint = hashlib.sha256(
        (principal.issuer + "\\0" + principal.subject).encode("utf-8")
    ).hexdigest()
    bound_request = {
        "schema": "professor-owner-approval-v1",
        "owner_fingerprint": owner_fingerprint,
        "tenant_id": principal.tenant_id,
        "action_id": action_id,
        "action_version": action_version,
        "parameters": json.loads(canonical_parameters),
        "target_ref": target_ref.strip(),
        "target_version": target_version.strip(),
        "expires_at": expires_at,
    }
    encoded = json.dumps(
        bound_request, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    digest = hashlib.sha256(encoded).hexdigest()
    return OwnerApprovalReference(
        reference="professor-owner-approval:v1:" + digest,
        action_id=action_id,
        action_version=action_version,
        target_ref=target_ref.strip(),
        target_version=target_version.strip(),
        expires_at=expires_at,
    )
