"""Privileged, tenant/owner-scoped HTTP interface for Professor request recovery."""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .http_identity import require_verified_principal
from .identity_policy import AuthorizationDenied, RequestPrincipal
from .tenant_professor_recovery import (
    RecoveryDecisionConflict,
    RecoveryLedgerIntegrityError,
    RecoveryRequestNotFound,
    TenantProfessorRecoveryRepository,
)

router = APIRouter()


class RecoveryDecisionInput(BaseModel):
    model_config = {"extra": "forbid"}
    decision: str = Field(min_length=1, max_length=32)
    reason: str = Field(min_length=20, max_length=2000)


def _recovery_repository(request: Request, principal: RequestPrincipal):
    path = getattr(request.app.state, "tenant_data_path", None)
    if not path:
        raise HTTPException(status_code=503, detail="Professor recovery storage is not configured.")
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    return db, TenantProfessorRecoveryRepository(db, principal)


@router.get("/professor/requests/{idempotency_key}/recovery")
def inspect_professor_request_recovery(
    idempotency_key: str,
    request: Request,
    principal: RequestPrincipal = Depends(require_verified_principal),
):
    db, repository = _recovery_repository(request, principal)
    try:
        return repository.inspect(key=idempotency_key)
    except AuthorizationDenied:
        raise HTTPException(status_code=403, detail="Professor request reconciliation denied.") from None
    except RecoveryRequestNotFound:
        raise HTTPException(status_code=404, detail="Request not found.") from None
    except RecoveryLedgerIntegrityError:
        raise HTTPException(status_code=500, detail="Professor recovery ledger integrity verification failed.") from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Professor recovery storage is temporarily unavailable.") from None
    finally:
        db.close()


@router.post("/professor/requests/{idempotency_key}/recovery")
def decide_professor_request_recovery(
    idempotency_key: str,
    payload: RecoveryDecisionInput,
    request: Request,
    principal: RequestPrincipal = Depends(require_verified_principal),
):
    db, repository = _recovery_repository(request, principal)
    try:
        event = repository.decide(
            key=idempotency_key, decision=payload.decision, reason=payload.reason,
        )
        return {
            "event_id": event.event_id,
            "idempotency_key": event.idempotency_key,
            "decision": event.decision,
            "reason": event.reason,
            "operator_issuer": event.operator_issuer,
            "operator_subject": event.operator_subject,
            "created_at": event.created_at,
            "previous_hash": event.previous_hash,
            "event_hash": event.event_hash,
            "execution_enabled": False,
        }
    except AuthorizationDenied:
        raise HTTPException(status_code=403, detail="Professor request reconciliation denied.") from None
    except RecoveryRequestNotFound:
        raise HTTPException(status_code=404, detail="Request not found.") from None
    except RecoveryDecisionConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Professor recovery storage is temporarily unavailable.") from None
    finally:
        db.close()
