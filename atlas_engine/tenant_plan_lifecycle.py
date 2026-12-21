"""Safe tenant plan preparation boundary: validate policy, then mark READY.

This route never approves, claims, dispatches or executes a step. A plan can
become READY only when every step is structurally eligible under the trusted
application capability catalogue and the verified caller's scopes.
"""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, status

from .capability_registry import CapabilityRegistry
from .http_identity import require_verified_principal
from .identity_policy import AuthorizationDenied
from .orchestration_coordinator import StepReadiness, preview_plan
from .plan_contract import PlanState, ProfessorPlan
from .tenant_plan_repository import (
    TenantPlanConflict,
    TenantPlanNotFound,
    TenantPlanRepository,
)

router = APIRouter()


def _readiness_payload(preview):
    return {
        "plan_id": preview.plan_id,
        "plan_state": preview.plan_state.value,
        "ordered_step_ids": list(preview.ordered_step_ids),
        "structurally_ready_step_ids": list(preview.structurally_ready_step_ids),
        "blocked_step_ids": list(preview.blocked_step_ids),
        "execution_enabled": False,
        "steps": [
            {
                "step_id": item.step_id,
                "capability": item.capability,
                "capability_version": item.capability_version,
                "readiness": item.readiness.value,
                "reasons": list(item.reasons),
            }
            for item in preview.steps
        ],
    }


@router.post("/professor/tenant/plans/{plan_id}/prepare")
def prepare_tenant_professor_plan(
    plan_id: str,
    request: Request,
    principal=Depends(require_verified_principal),
):
    """Validate a DRAFT against trusted capability policy before marking READY."""
    database_path = getattr(request.app.state, "tenant_data_path", None)
    if not database_path:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Tenant plan storage is not configured.",
        )
    registry = getattr(request.app.state, "tenant_capability_registry", None)
    if not isinstance(registry, CapabilityRegistry):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Trusted capability catalogue is not configured.",
        )

    connection = sqlite3.connect(database_path, timeout=5)
    connection.row_factory = sqlite3.Row
    try:
        repository = TenantPlanRepository(connection, principal)
        plan = repository.get(plan_id)
        if plan.state is not PlanState.DRAFT:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Only a DRAFT plan can be prepared.",
            )

        candidate = ProfessorPlan(
            plan_id=plan.plan_id,
            objective=plan.objective,
            acceptance_criteria=plan.acceptance_criteria,
            steps=plan.steps,
            state=PlanState.READY,
            approval_reference=None,
        )
        preview = preview_plan(
            candidate, registry, granted_scopes=principal.scopes
        )
        if preview.blocked_step_ids:
            return {
                "status": "blocked",
                "state": PlanState.DRAFT.value,
                "readiness": _readiness_payload(preview),
                "execution_enabled": False,
            }

        ready_plan = repository.transition(
            plan_id,
            expected_state=PlanState.DRAFT,
            new_state=PlanState.READY,
        )
        return {
            "status": "prepared",
            "plan_id": ready_plan.plan_id,
            "tenant_id": principal.tenant_id,
            "state": ready_plan.state.value,
            "readiness": _readiness_payload(preview),
            "execution_enabled": False,
            "next_boundary": "Human review and action-bound approval remain separate; no execution is available.",
        }
    except AuthorizationDenied:
        raise HTTPException(status_code=403, detail="Tenant plan preparation denied.") from None
    except TenantPlanNotFound:
        raise HTTPException(status_code=404, detail="Plan was not found.") from None
    except TenantPlanConflict:
        raise HTTPException(status_code=409, detail="Plan state changed; inspect it before retrying.") from None
    except sqlite3.Error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Tenant plan storage is temporarily unavailable.",
        ) from None
    finally:
        connection.close()


@router.get("/professor/tenant/plans/{plan_id}/preview")
def preview_tenant_professor_plan(
    plan_id: str,
    request: Request,
    principal=Depends(require_verified_principal),
):
    """Return a non-mutating readiness preview for a tenant-owned DRAFT."""
    database_path = getattr(request.app.state, "tenant_data_path", None)
    if not database_path:
        raise HTTPException(status_code=503, detail="Tenant plan storage is not configured.")
    registry = getattr(request.app.state, "tenant_capability_registry", None)
    if not isinstance(registry, CapabilityRegistry):
        raise HTTPException(status_code=503, detail="Trusted capability catalogue is not configured.")
    connection = sqlite3.connect(database_path, timeout=5)
    connection.row_factory = sqlite3.Row
    try:
        repository = TenantPlanRepository(connection, principal)
        plan = repository.get(plan_id)
        if plan.state is not PlanState.DRAFT:
            raise HTTPException(status_code=409, detail="Only a DRAFT plan can be previewed.")
        # Evaluate the DRAFT as a hypothetical READY plan without persisting
        # any state transition. The preview engine intentionally blocks DRAFT
        # plans, while this endpoint must report future readiness.
        candidate = ProfessorPlan(
            plan_id=plan.plan_id,
            objective=plan.objective,
            acceptance_criteria=plan.acceptance_criteria,
            steps=plan.steps,
            state=PlanState.READY,
            approval_reference=None,
        )
        preview = preview_plan(candidate, registry, granted_scopes=principal.scopes)
        return {
            "status": "blocked" if preview.blocked_step_ids else "preview_ready",
            "readiness": _readiness_payload(preview),
            "mutated": False,
            "execution_enabled": False,
            "next_step": "Review the preview; call the separate prepare endpoint only when satisfied.",
        }
    except AuthorizationDenied:
        raise HTTPException(status_code=403, detail="Tenant plan access denied.") from None
    except TenantPlanNotFound:
        raise HTTPException(status_code=404, detail="Plan was not found.") from None
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Tenant plan storage is temporarily unavailable.") from None
    finally:
        connection.close()



@router.post("/professor/tenant/plans/{plan_id}/request-approval")
def request_tenant_professor_plan_approval(
    plan_id: str,
    request: Request,
    principal=Depends(require_verified_principal),
):
    """Move a valid side-effect plan to owner review without approving or executing it."""
    database_path = getattr(request.app.state, "tenant_data_path", None)
    if not database_path:
        raise HTTPException(status_code=503, detail="Tenant plan storage is not configured.")
    registry = getattr(request.app.state, "tenant_capability_registry", None)
    if not isinstance(registry, CapabilityRegistry):
        raise HTTPException(status_code=503, detail="Trusted capability catalogue is not configured.")

    connection = sqlite3.connect(database_path, timeout=5)
    connection.row_factory = sqlite3.Row
    try:
        repository = TenantPlanRepository(connection, principal)
        plan = repository.get(plan_id)
        if plan.state is not PlanState.DRAFT:
            raise HTTPException(status_code=409, detail="Only a DRAFT plan can request approval.")
        if not plan.requires_human_approval:
            raise HTTPException(
                status_code=409,
                detail="This plan does not contain a step that requires human approval.",
            )

        candidate = ProfessorPlan(
            plan_id=plan.plan_id,
            objective=plan.objective,
            acceptance_criteria=plan.acceptance_criteria,
            steps=plan.steps,
            state=PlanState.READY,
            approval_reference=None,
        )
        preview = preview_plan(candidate, registry, granted_scopes=principal.scopes)
        readiness = {item.step_id: item.readiness for item in preview.steps}
        approval_eligible = {}
        for step_id in plan.topological_order():
            step = next(item for item in plan.steps if item.step_id == step_id)
            state = readiness[step_id]
            if state in {
                StepReadiness.STRUCTURALLY_READY,
                StepReadiness.APPROVAL_UNVERIFIED,
            }:
                approval_eligible[step_id] = True
            elif state is StepReadiness.BLOCKED_DEPENDENCY:
                approval_eligible[step_id] = all(
                    approval_eligible.get(dependency, False)
                    for dependency in step.depends_on
                )
            else:
                approval_eligible[step_id] = False

        blocked = [
            item.step_id for item in preview.steps
            if not approval_eligible.get(item.step_id, False)
        ]
        if blocked:
            return {
                "status": "blocked",
                "plan_id": plan.plan_id,
                "state": PlanState.DRAFT.value,
                "blocked_step_ids": blocked,
                "readiness": _readiness_payload(preview),
                "execution_enabled": False,
            }

        awaiting = repository.transition(
            plan_id,
            expected_state=PlanState.DRAFT,
            new_state=PlanState.AWAITING_APPROVAL,
        )
        return {
            "status": "awaiting_owner_approval",
            "plan_id": awaiting.plan_id,
            "state": awaiting.state.value,
            "approval_binding_endpoint": f"/professor/tenant/plans/{plan_id}/approval-binding",
            "execution_enabled": False,
            "next_boundary": "The owner must review and approve this exact plan version; no execution is available.",
        }
    except AuthorizationDenied:
        raise HTTPException(status_code=403, detail="Tenant plan approval request denied.") from None
    except TenantPlanNotFound:
        raise HTTPException(status_code=404, detail="Plan was not found.") from None
    except TenantPlanConflict:
        raise HTTPException(status_code=409, detail="Plan state changed; inspect it before retrying.") from None
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Tenant plan storage is temporarily unavailable.") from None
    finally:
        connection.close()
