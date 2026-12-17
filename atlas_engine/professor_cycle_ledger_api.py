"""Authenticated HTTP boundary for Professor's improvement-cycle ledger.

This first API slice exposes tenant/owner-scoped event append and read only.
It does not run a cycle, invoke a model, create Git branches, approve code,
schedule work, merge, deploy, or perform external actions.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .http_identity import require_verified_principal
from .identity_policy import AuthorizationDenied, RequestPrincipal
from .professor_cycle_ledger import (
    CycleLedgerConflict,
    CycleLedgerError,
    TenantProfessorCycleLedger,
)

router = APIRouter()


class CycleEventInput(BaseModel):
    model_config = {"extra": "forbid"}
    event_key: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]{1,128}$")
    event_type: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]{1,128}$")
    payload: dict[str, Any] = Field(default_factory=dict)


def _ledger(request: Request, principal: RequestPrincipal):
    path = getattr(request.app.state, "tenant_data_path", None)
    if not path:
        raise HTTPException(status_code=503, detail="Professor improvement-cycle storage is not configured.")
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    return db, TenantProfessorCycleLedger(db, principal)


def _event_payload(event):
    return {
        "cycle_id": event.cycle_id,
        "sequence": event.sequence,
        "event_key": event.event_key,
        "event_type": event.event_type,
        "payload": event.payload,
        "created_at": event.created_at,
    }


@router.post("/professor/improvement-cycles/{cycle_id}/events", status_code=201)
def append_improvement_cycle_event(
    cycle_id: str,
    payload: CycleEventInput,
    request: Request,
    principal: RequestPrincipal = Depends(require_verified_principal),
):
    db, ledger = _ledger(request, principal)
    try:
        event = ledger.append(
            cycle_id=cycle_id,
            event_key=payload.event_key,
            event_type=payload.event_type,
            payload=payload.payload,
        )
        return {
            "event": _event_payload(event),
            "execution_enabled": False,
            "message": "Event recorded in the authenticated tenant's append-only ledger.",
        }
    except AuthorizationDenied:
        raise HTTPException(status_code=403, detail="Improvement-cycle write access denied.") from None
    except CycleLedgerConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except CycleLedgerError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Professor improvement-cycle storage is temporarily unavailable.") from None
    finally:
        db.close()


@router.get("/professor/improvement-cycles/{cycle_id}/events")
def list_improvement_cycle_events(
    cycle_id: str,
    request: Request,
    limit: int = 100,
    principal: RequestPrincipal = Depends(require_verified_principal),
):
    db, ledger = _ledger(request, principal)
    try:
        events = ledger.list_events(cycle_id=cycle_id, limit=limit)
        return {
            "cycle_id": cycle_id,
            "events": [_event_payload(event) for event in events],
            "execution_enabled": False,
        }
    except AuthorizationDenied:
        raise HTTPException(status_code=403, detail="Improvement-cycle read access denied.") from None
    except CycleLedgerError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Professor improvement-cycle storage is temporarily unavailable.") from None
    finally:
        db.close()
