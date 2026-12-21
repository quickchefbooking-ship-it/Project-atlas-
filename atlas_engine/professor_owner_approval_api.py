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
from .professor_approval_ledger import (
    ApprovalLedgerConflict,
    ApprovalLedgerError,
    TenantOwnerApprovalLedger,
)

router = APIRouter()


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
