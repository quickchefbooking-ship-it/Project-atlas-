"""Authenticated API for exact-action owner approval records.

These endpoints record and consume approvals only. They never execute actions.
"""
from __future__ import annotations

import os
import sqlite3
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .http_identity import require_verified_principal
from .identity_policy import AuthorizationDenied, RequestPrincipal
from .tenant_plan_repository import TenantPlanRepository, TenantPlanNotFound, TenantPlanConflict
from .tenant_plan_approval import (
    consume_approval_and_approve_plan,
    tenant_plan_approval_binding,
)
from .professor_approval_ledger import (
    ApprovalLedgerConflict,
    ApprovalLedgerError,
    TenantOwnerApprovalLedger,
)

router = APIRouter()


class TenantPlanApprovalInput(BaseModel):
    model_config = {"extra": "forbid"}
    reference: str = Field(min_length=40, max_length=128)


class OwnerApprovalCreateInput(BaseModel):
    model_config = {"extra": "forbid"}
    action_id: str = Field(min_length=2, max_length=128, pattern=r"^[a-z][a-z0-9_.:-]{1,127}$")
    action_version: int = Field(ge=1, strict=True)
    parameters: dict[str, Any]
    target_ref: str = Field(min_length=1, max_length=512)
    target_version: str = Field(min_length=1, max_length=256)
    expires_in_seconds: int = Field(default=300, ge=60, le=900, strict=True)


class OwnerApprovalConsumeInput(BaseModel):
    model_config = {"extra": "forbid"}
    reference: str = Field(min_length=40, max_length=128)
    action_id: str = Field(min_length=2, max_length=128, pattern=r"^[a-z][a-z0-9_.:-]{1,127}$")
    action_version: int = Field(ge=1, strict=True)
    parameters: dict[str, Any]
    target_ref: str = Field(min_length=1, max_length=512)
    target_version: str = Field(min_length=1, max_length=256)


def _owner_ledger(request: Request, principal: RequestPrincipal):
    path = getattr(request.app.state, "tenant_data_path", None)
    if not path:
        raise HTTPException(status_code=503, detail="Professor tenant storage is not configured.")
    owner_issuer = os.getenv("ATLAS_OWNER_OIDC_ISSUER", "").strip()
    owner_subject = os.getenv("ATLAS_OWNER_OIDC_SUBJECT", "").strip()
    if not owner_issuer or not owner_subject:
        raise HTTPException(status_code=503, detail="Professor owner approval identity is not configured.")
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        ledger = TenantOwnerApprovalLedger(
            db,
            principal,
            configured_owner_issuer=owner_issuer,
            configured_owner_subject=owner_subject,
        )
    except AuthorizationDenied:
        db.close()
        raise HTTPException(status_code=403, detail="Owner approval access denied.") from None
    return db, ledger


@router.post("/professor/owner-approvals", status_code=201)
def create_owner_approval(
    payload: OwnerApprovalCreateInput,
    request: Request,
    principal: RequestPrincipal = Depends(require_verified_principal),
):
    db, ledger = _owner_ledger(request, principal)
    try:
        now = int(time.time())
        approval = ledger.register(
            action_id=payload.action_id,
            action_version=payload.action_version,
            parameters=payload.parameters,
            target_ref=payload.target_ref,
            target_version=payload.target_version,
            expires_at=now + payload.expires_in_seconds,
            now=now,
        )
        return {
            "status": "approval_recorded",
            "reference": approval.reference,
            "action_id": approval.action_id,
            "action_version": approval.action_version,
            "target_ref": approval.target_ref,
            "target_version": approval.target_version,
            "expires_at": approval.expires_at,
            "execution_enabled": False,
        }
    except ApprovalLedgerConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except (ApprovalLedgerError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Professor approval storage is temporarily unavailable.") from None
    finally:
        db.close()


@router.post("/professor/owner-approvals/consume")
def consume_owner_approval(
    payload: OwnerApprovalConsumeInput,
    request: Request,
    principal: RequestPrincipal = Depends(require_verified_principal),
):
    db, ledger = _owner_ledger(request, principal)
    try:
        consumed = ledger.consume(
            reference=payload.reference,
            action_id=payload.action_id,
            action_version=payload.action_version,
            parameters=payload.parameters,
            target_ref=payload.target_ref,
            target_version=payload.target_version,
            now=int(time.time()),
        )
        return {
            "status": "approval_consumed",
            "reference": consumed.reference,
            "action_id": consumed.action_id,
            "action_version": consumed.action_version,
            "target_ref": consumed.target_ref,
            "target_version": consumed.target_version,
            "consumed_at": consumed.consumed_at,
            "execution_enabled": False,
            "message": "Approval was consumed once. No action was executed.",
        }
    except ApprovalLedgerConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except ApprovalLedgerError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Professor approval storage is temporarily unavailable.") from None
    finally:
        db.close()



@router.get("/professor/tenant/plans/{plan_id}/approval-binding")
def get_tenant_plan_approval_binding(
    plan_id: str,
    request: Request,
    principal: RequestPrincipal = Depends(require_verified_principal),
):
    """Return the exact plan digest and action parameters for owner review."""
    db, ledger = _owner_ledger(request, principal)
    try:
        repository = TenantPlanRepository(db, principal)
        plan = repository.get(plan_id)
        binding = tenant_plan_approval_binding(plan, principal.tenant_id)
        return {
            "status": "approval_review_required",
            "plan_id": plan.plan_id,
            "plan_state": plan.state.value,
            "binding": binding,
            "execution_enabled": False,
            "message": "Review this exact plan version before recording owner approval.",
        }
    except AuthorizationDenied:
        raise HTTPException(status_code=403, detail="Tenant plan review denied.") from None
    except TenantPlanNotFound:
        raise HTTPException(status_code=404, detail="Plan was not found.") from None
    except (ApprovalLedgerError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Professor tenant storage is temporarily unavailable.") from None
    finally:
        db.close()


@router.post("/professor/tenant/plans/{plan_id}/approve")
def approve_tenant_plan(
    plan_id: str,
    payload: TenantPlanApprovalInput,
    request: Request,
    principal: RequestPrincipal = Depends(require_verified_principal),
):
    """Atomically consume the exact owner approval and approve plan metadata."""
    db, ledger = _owner_ledger(request, principal)
    try:
        approved, consumed = consume_approval_and_approve_plan(
            ledger,
            reference=payload.reference,
            plan_id=plan_id,
            now=int(time.time()),
        )
        return {
            "status": "plan_approved",
            "plan_id": approved.plan_id,
            "plan_state": approved.state.value,
            "approval_reference": consumed.reference,
            "consumed_at": consumed.consumed_at,
            "execution_enabled": False,
            "message": "The plan metadata is approved. No task was claimed, dispatched or executed.",
        }
    except AuthorizationDenied:
        raise HTTPException(status_code=403, detail="Tenant plan approval denied.") from None
    except (ApprovalLedgerConflict, TenantPlanConflict) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except TenantPlanNotFound:
        raise HTTPException(status_code=404, detail="Plan was not found.") from None
    except ApprovalLedgerError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Professor tenant storage is temporarily unavailable.") from None
    finally:
        db.close()
