"""Read-only authenticated directory for THE PROFESSOR's department leads."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status

from .http_identity import require_verified_principal
from .identity_policy import RequestPrincipal

router = APIRouter()


@router.get("/professor/departments")
def list_department_bosses(
    request: Request,
    principal: RequestPrincipal = Depends(require_verified_principal),
):
    """Return the trusted boss catalogue without enabling or executing departments."""
    if "professor:chat" not in principal.scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Professor access denied.")

    departments = getattr(request.app.state, "department_registry", None)
    bosses = getattr(request.app.state, "department_boss_registry", None)
    if departments is None or bosses is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Professor department directory is not configured.",
        )

    result = []
    for definition in departments.list_definitions():
        boss = bosses.boss_for_department(definition.module_id)
        if boss is None:
            continue
        result.append({
            "department_id": definition.module_id,
            "name": definition.display_name,
            "lifecycle_state": definition.lifecycle_state,
            "tenant_enablement": "not_provisioned",
            "boss": {
                "boss_id": boss.boss_id,
                "title": boss.title,
                "mandate": boss.mandate,
                "reports_to": boss.reports_to,
                "permitted_work_types": list(boss.permitted_work_types),
            },
        })

    return {
        "departments": result,
        "count": len(result),
        "execution_enabled": False,
        "external_actions_enabled": False,
    }
