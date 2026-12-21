"""Atomic owner approval and tenant-plan transition.

Approval consumption and the AWAITING_APPROVAL -> APPROVED transition share
one SQLite transaction. This module does not dispatch or execute plan steps.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from typing import Any

from .identity_policy import AuthorizationDenied, authorize_tenant_resource
from .plan_contract import PlanState, ProfessorPlan
from .plan_repository import _decode_plan, _encode_plan
from .tenant_plan_repository import TenantPlanConflict, TenantPlanNotFound
from .professor_approval_ledger import (
    ApprovalLedgerConflict,
    ApprovalLedgerError,
    ConsumedApproval,
    TenantOwnerApprovalLedger,
)

PLAN_APPROVAL_ACTION = "professor.tenant_plan.approve"
PLAN_APPROVAL_ACTION_VERSION = 1


def tenant_plan_approval_binding(plan: ProfessorPlan, tenant_id: str) -> dict[str, Any]:
    """Return the exact action binding an owner must review and approve."""
    if not isinstance(plan, ProfessorPlan):
        raise TypeError("A validated ProfessorPlan is required.")
    if not isinstance(tenant_id, str) or not tenant_id.strip():
        raise ValueError("A tenant identifier is required.")
    if plan.state is not PlanState.AWAITING_APPROVAL or not plan.requires_human_approval:
        raise ValueError("Only a plan awaiting human approval can be bound.")
    encoded = _encode_plan(plan)
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    return {
        "action_id": PLAN_APPROVAL_ACTION,
        "action_version": PLAN_APPROVAL_ACTION_VERSION,
        "parameters": {"plan_id": plan.plan_id, "plan_sha256": digest},
        "target_ref": f"tenant-plan:{tenant_id}:{plan.plan_id}",
        "target_version": f"sha256:{digest}",
    }


def consume_approval_and_approve_plan(
    ledger: TenantOwnerApprovalLedger,
    *,
    reference: str,
    plan_id: str,
    now: int,
) -> tuple[ProfessorPlan, ConsumedApproval]:
    """Consume exact owner approval and approve its unchanged plan atomically."""
    if not isinstance(ledger, TenantOwnerApprovalLedger):
        raise TypeError("A verified tenant owner approval ledger is required.")
    principal = ledger.principal
    authorize_tenant_resource(principal, principal.tenant_id, {"plans:write"})
    if not isinstance(plan_id, str) or not plan_id.strip() or len(plan_id) > 128:
        raise ApprovalLedgerError("A valid plan identifier is required.")
    if type(now) is not int or now < 0:
        raise ApprovalLedgerError("Approval time must be a non-negative integer.")
    db = ledger.db
    try:
        db.execute("BEGIN IMMEDIATE")
        plan_row = db.execute(
            """SELECT state, plan_json FROM tenant_professor_plans
               WHERE tenant_id=? AND plan_id=?""",
            (principal.tenant_id, plan_id),
        ).fetchone()
        if plan_row is None:
            raise TenantPlanNotFound("Plan was not found.")
        current = _decode_plan(plan_row["plan_json"])
        if plan_row["state"] != current.state.value:
            raise ApprovalLedgerError("Stored plan state does not match its canonical plan record.")
        stored_steps = db.execute(
            """SELECT step_id, ordinal, capability, capability_version, risk
               FROM tenant_professor_plan_steps
               WHERE tenant_id=? AND plan_id=? ORDER BY ordinal""",
            (principal.tenant_id, plan_id),
        ).fetchall()
        expected_steps = [
            (step.step_id, index, step.capability, step.capability_version, step.risk.value)
            for index, step in enumerate(current.steps)
        ]
        actual_steps = [
            (row["step_id"], row["ordinal"], row["capability"], row["capability_version"], row["risk"])
            for row in stored_steps
        ]
        if actual_steps != expected_steps:
            raise ApprovalLedgerError("Stored plan steps do not match the canonical plan record.")
        if current.state is not PlanState.AWAITING_APPROVAL or not current.requires_human_approval:
            raise TenantPlanConflict("Plan is not awaiting human approval.")
        binding = tenant_plan_approval_binding(current, principal.tenant_id)
        parameters_json = json.dumps(
            binding["parameters"], ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False,
        )
        approval_row = db.execute(
            """SELECT * FROM professor_owner_approvals
               WHERE reference=? AND tenant_id=? AND owner_key=?""",
            (reference, principal.tenant_id, ledger.owner_key),
        ).fetchone()
        if approval_row is None:
            raise ApprovalLedgerError("Approval reference was not found.")
        if now >= approval_row["expires_at"]:
            raise ApprovalLedgerError("Approval reference has expired.")
        if (
            approval_row["action_id"] != binding["action_id"]
            or approval_row["action_version"] != binding["action_version"]
            or approval_row["parameters_json"] != parameters_json
            or approval_row["target_ref"] != binding["target_ref"]
            or approval_row["target_version"] != binding["target_version"]
        ):
            raise ApprovalLedgerError("Approval does not match this exact plan version.")
        from .professor_owner_approval import create_owner_approval_reference
        expected = create_owner_approval_reference(
            principal,
            configured_owner_issuer=ledger.configured_owner_issuer,
            configured_owner_subject=ledger.configured_owner_subject,
            action_id=binding["action_id"],
            action_version=binding["action_version"],
            parameters=binding["parameters"],
            target_ref=binding["target_ref"],
            target_version=binding["target_version"],
            expires_at=approval_row["expires_at"],
            now=now,
        )
        if expected.reference != reference:
            raise ApprovalLedgerError("Approval reference integrity check failed.")

        approved = ProfessorPlan(
            plan_id=current.plan_id,
            objective=current.objective,
            acceptance_criteria=current.acceptance_criteria,
            steps=current.steps,
            state=PlanState.APPROVED,
            approval_reference=reference,
        )
        db.execute(
            """INSERT INTO professor_owner_approval_consumptions
               (reference,tenant_id,owner_key,consumed_at) VALUES(?,?,?,?)""",
            (reference, principal.tenant_id, ledger.owner_key, now),
        )
        updated = db.execute(
            """UPDATE tenant_professor_plans SET state=?,plan_json=?,updated_at=CURRENT_TIMESTAMP
               WHERE tenant_id=? AND plan_id=? AND state=?""",
            (PlanState.APPROVED.value, _encode_plan(approved), principal.tenant_id,
             plan_id, PlanState.AWAITING_APPROVAL.value),
        )
        if updated.rowcount != 1:
            raise ApprovalLedgerError("Plan state changed concurrently.")
        db.execute(
            """INSERT INTO tenant_professor_plan_transitions
               (tenant_id,plan_id,from_state,to_state,actor_issuer,actor_subject)
               VALUES(?,?,?,?,?,?)""",
            (principal.tenant_id, plan_id, PlanState.AWAITING_APPROVAL.value,
             PlanState.APPROVED.value, principal.issuer, principal.subject),
        )
        db.commit()
        consumed = ConsumedApproval(
            reference=reference,
            action_id=binding["action_id"],
            action_version=binding["action_version"],
            target_ref=binding["target_ref"],
            target_version=binding["target_version"],
            consumed_at=now,
        )
        return approved, consumed
    except sqlite3.IntegrityError:
        db.rollback()
        raise ApprovalLedgerConflict("Approval reference has already been consumed.") from None
    except Exception:
        db.rollback()
        raise
