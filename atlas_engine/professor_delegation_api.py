"""Authenticated proposal-only API for Professor-to-boss delegation."""
from __future__ import annotations

import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from .department_leadership import DepartmentBossRegistry
from .department_reasoning import DepartmentBossReasoningService, DepartmentReasoningNotConfigured
from .department_reporting import DepartmentProgressReport, TenantDepartmentReportRepository
from .http_identity import require_verified_principal
from .identity_policy import AuthorizationDenied, RequestPrincipal
from .tenant_department_delegations import (
    DelegationNotFound,
    TenantDepartmentDelegationRepository,
)
from .tenant_professor_memory import (
    TenantProfessorMemoryRepository,
    initialize_tenant_memory_schema,
)

router = APIRouter()


class DelegationProposalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    department_id: str = Field(min_length=1, max_length=80)
    task: str = Field(min_length=1, max_length=4000)
    desired_outcome: str = Field(min_length=1, max_length=1000)
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    work_type: str = Field(min_length=1, max_length=80)


class DepartmentReportInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: Literal["queued", "in_progress", "blocked", "completed", "needs_review"]
    progress_percent: int = Field(ge=0, le=100)
    summary: str = Field(min_length=1, max_length=4000)
    evidence_refs: list[str] = Field(default_factory=list, max_length=32)
    blockers: list[str] = Field(default_factory=list, max_length=32)
    recommendations: list[str] = Field(default_factory=list, max_length=32)


def _repository(request: Request, principal: RequestPrincipal):
    database_path = getattr(request.app.state, "tenant_data_path", None)
    if not database_path:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Tenant delegation storage is not configured.",
        )
    connection = sqlite3.connect(database_path, timeout=5)
    connection.row_factory = sqlite3.Row
    return connection, TenantDepartmentDelegationRepository(connection, principal)


@router.post("/professor/delegations", status_code=status.HTTP_201_CREATED)
def propose_department_delegation(
    payload: DelegationProposalInput,
    request: Request,
    principal: RequestPrincipal = Depends(require_verified_principal),
):
    """Persist a bounded proposal; department enablement comes only from server state."""
    bosses = getattr(request.app.state, "department_boss_registry", None)
    if not isinstance(bosses, DepartmentBossRegistry):
        raise HTTPException(status_code=503, detail="Trusted department leadership is not configured.")

    # This mapping is populated only by trusted server-side tenant provisioning.
    # Client input is never accepted as proof that a department is enabled.
    enabled_by_tenant = getattr(request.app.state, "tenant_enabled_department_ids", None)
    if not isinstance(enabled_by_tenant, dict):
        raise HTTPException(status_code=503, detail="Trusted tenant department configuration is unavailable.")
    enabled_ids = enabled_by_tenant.get(principal.tenant_id, ())
    connection = None
    try:
        order = bosses.delegate(
            principal=principal,
            enabled_department_ids=enabled_ids,
            department_id=payload.department_id,
            task=payload.task,
            desired_outcome=payload.desired_outcome,
            priority=payload.priority,
            work_type=payload.work_type,
        )
        connection, repository = _repository(request, principal)
        record = repository.create(order)
        return {
            "status": "proposed",
            "delegation": record,
            "execution_enabled": False,
            "external_actions_enabled": False,
        }
    except AuthorizationDenied:
        raise HTTPException(status_code=403, detail="Department delegation denied.") from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Delegation storage is temporarily unavailable.") from None
    finally:
        if connection is not None:
            connection.close()


@router.post("/professor/delegations/{delegation_id}/brief")
def create_department_boss_brief(
    delegation_id: str,
    request: Request,
    principal: RequestPrincipal = Depends(require_verified_principal),
):
    """Ask the configured text-only provider for a non-executable boss analysis draft."""
    bosses = getattr(request.app.state, "department_boss_registry", None)
    service = getattr(request.app.state, "department_reasoning_service", None)
    if not isinstance(bosses, DepartmentBossRegistry):
        raise HTTPException(status_code=503, detail="Trusted department leadership is not configured.")
    if not isinstance(service, DepartmentBossReasoningService) or not service.is_configured:
        raise HTTPException(status_code=503, detail="No free/local department reasoning provider is configured.")
    connection = None
    try:
        connection, repository = _repository(request, principal)
        delegation = repository.get(delegation_id)
        boss = bosses.get(delegation["boss_id"])
        if boss is None:
            raise HTTPException(status_code=503, detail="The delegation's department boss is unavailable.")
        # Checkpoint 3 learning-to-department loop: only owner-approved,
        # unexpired trusted memory may inform a department brief, and only
        # when the verified principal holds memory:read. Without that scope
        # the brief proceeds lesson-free rather than widening access.
        approved_memory: tuple[dict, ...] = ()
        if "memory:read" in principal.scopes:
            initialize_tenant_memory_schema(connection)
            query = (delegation["task"] + " " + delegation["desired_outcome"])[:1000]
            approved_memory = TenantProfessorMemoryRepository(
                connection, principal
            ).retrieve(query, limit=5)
        brief = service.prepare_brief(
            boss=boss, delegation=delegation, approved_memory=approved_memory
        )
        return {
            "status": brief.status,
            "brief": {
                "boss_id": brief.boss_id,
                "delegation_id": brief.delegation_id,
                "text": brief.text,
                "provider": brief.provider,
                "model": brief.model,
                "lesson_provenance": list(brief.lesson_provenance),
                "memory_conflicts": [
                    {
                        "first_id": conflict.first_id,
                        "second_id": conflict.second_id,
                        "reason": conflict.reason,
                    }
                    for conflict in brief.memory_conflicts
                ],
            },
            "execution_enabled": False,
            "external_actions_enabled": False,
            "human_review_required": True,
        }
    except AuthorizationDenied:
        raise HTTPException(status_code=403, detail="Department delegation access denied.") from None
    except DelegationNotFound:
        raise HTTPException(status_code=404, detail="Delegation proposal was not found.") from None
    except DepartmentReasoningNotConfigured:
        raise HTTPException(status_code=503, detail="No free/local department reasoning provider is configured.") from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Delegation storage is temporarily unavailable.") from None
    finally:
        if connection is not None:
            connection.close()


@router.get("/professor/delegations")
def list_department_delegations(
    request: Request,
    limit: int = 50,
    principal: RequestPrincipal = Depends(require_verified_principal),
):
    connection = None
    try:
        connection, repository = _repository(request, principal)
        records = repository.list(limit=limit)
        return {
            "delegations": list(records),
            "count": len(records),
            "execution_enabled": False,
            "external_actions_enabled": False,
        }
    except AuthorizationDenied:
        raise HTTPException(status_code=403, detail="Department delegation access denied.") from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Delegation storage is temporarily unavailable.") from None
    finally:
        if connection is not None:
            connection.close()


@router.post("/professor/delegations/{delegation_id}/reports", status_code=status.HTTP_201_CREATED)
def create_department_report(
    delegation_id: str,
    payload: DepartmentReportInput,
    request: Request,
    principal: RequestPrincipal = Depends(require_verified_principal),
):
    """Persist a boss progress report as immutable evidence; never execute work."""
    connection = None
    try:
        connection, _ = _repository(request, principal)
        reports = TenantDepartmentReportRepository(connection, principal)
        report = DepartmentProgressReport(
            delegation_id=delegation_id,
            state=payload.state,
            progress_percent=payload.progress_percent,
            summary=payload.summary,
            evidence_refs=tuple(payload.evidence_refs),
            blockers=tuple(payload.blockers),
            recommendations=tuple(payload.recommendations),
        )
        saved = reports.create(report)
        return {
            "status": "recorded",
            "report": saved,
            "execution_enabled": False,
            "external_actions_enabled": False,
        }
    except AuthorizationDenied:
        raise HTTPException(status_code=403, detail="Department report submission denied.") from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Department report storage is temporarily unavailable.") from None
    finally:
        if connection is not None:
            connection.close()


@router.get("/professor/reports")
def list_recent_department_reports(
    request: Request,
    limit: int = 100,
    principal: RequestPrincipal = Depends(require_verified_principal),
):
    """Return a bounded, tenant-scoped feed for the Professor command dashboard."""
    connection = None
    try:
        connection, _ = _repository(request, principal)
        reports = TenantDepartmentReportRepository(connection, principal)
        records = reports.list_recent(limit=limit)
        return {
            "reports": list(records),
            "count": len(records),
            "execution_enabled": False,
            "external_actions_enabled": False,
        }
    except AuthorizationDenied:
        raise HTTPException(status_code=403, detail="Department report access denied.") from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Department report storage is temporarily unavailable.") from None
    finally:
        if connection is not None:
            connection.close()


@router.get("/professor/delegations/{delegation_id}/reports")
def list_department_reports(
    delegation_id: str,
    request: Request,
    limit: int = 50,
    principal: RequestPrincipal = Depends(require_verified_principal),
):
    connection = None
    try:
        connection, _ = _repository(request, principal)
        reports = TenantDepartmentReportRepository(connection, principal)
        records = reports.list_for_delegation(delegation_id, limit=limit)
        return {
            "reports": list(records),
            "count": len(records),
            "execution_enabled": False,
            "external_actions_enabled": False,
        }
    except AuthorizationDenied:
        raise HTTPException(status_code=403, detail="Department report access denied.") from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Department report storage is temporarily unavailable.") from None
    finally:
        if connection is not None:
            connection.close()


@router.get("/professor/delegations/{delegation_id}")
def get_department_delegation(
    delegation_id: str,
    request: Request,
    principal: RequestPrincipal = Depends(require_verified_principal),
):
    connection = None
    try:
        connection, repository = _repository(request, principal)
        record = repository.get(delegation_id)
        return {
            "delegation": record,
            "execution_enabled": False,
            "external_actions_enabled": False,
        }
    except AuthorizationDenied:
        raise HTTPException(status_code=403, detail="Department delegation access denied.") from None
    except DelegationNotFound:
        raise HTTPException(status_code=404, detail="Delegation proposal was not found.") from None
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Delegation storage is temporarily unavailable.") from None
    finally:
        if connection is not None:
            connection.close()
