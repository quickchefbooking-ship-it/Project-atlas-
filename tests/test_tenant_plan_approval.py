import sqlite3

import pytest

from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.plan_contract import PlanState, PlanStep, ProfessorPlan, RiskClass
from atlas_engine.professor_approval_ledger import (
    ApprovalLedgerError, TenantOwnerApprovalLedger, initialize_owner_approval_ledger,
)
from atlas_engine.tenant_plan_approval import (
    consume_approval_and_approve_plan, tenant_plan_approval_binding,
)
from atlas_engine.tenant_plan_repository import (
    TenantPlanConflict, TenantPlanRepository, initialize_tenant_plan_schema,
)

ISSUER = "https://identity.example.test"
SUBJECT = "owner-123"


def principal(scopes=frozenset({"owner:approve", "plans:write", "plans:read"})):
    return RequestPrincipal(ISSUER, SUBJECT, "tenant-1", True, scopes)


def setup():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    initialize_owner_approval_ledger(db)
    initialize_tenant_plan_schema(db)
    p = principal()
    repo = TenantPlanRepository(db, p)
    plan = ProfessorPlan(
        "plan-atomic-1", "Publish a controlled report", ("Report is reviewed",),
        (PlanStep("publish", "reports.publish", "Publish report",
                  RiskClass.EXTERNAL_SIDE_EFFECT),),
    )
    repo.create(plan)
    ready = repo.transition(plan.plan_id, expected_state=PlanState.DRAFT,
                            new_state=PlanState.AWAITING_APPROVAL)
    ledger = TenantOwnerApprovalLedger(
        db, p, configured_owner_issuer=ISSUER, configured_owner_subject=SUBJECT,
    )
    return db, repo, ledger, ready


def register_for(ledger, plan, now=1000):
    binding = tenant_plan_approval_binding(plan, ledger.principal.tenant_id)
    return ledger.register(
        **binding, expires_at=now + 300, now=now,
    )


def test_exact_approval_and_plan_transition_commit_together():
    db, repo, ledger, plan = setup()
    approval = register_for(ledger, plan)
    approved, consumed = consume_approval_and_approve_plan(
        ledger, reference=approval.reference, plan_id=plan.plan_id, now=1100,
    )
    assert approved.state is PlanState.APPROVED
    assert approved.approval_reference == approval.reference
    assert repo.get(plan.plan_id).state is PlanState.APPROVED
    assert consumed.reference == approval.reference
    with pytest.raises(TenantPlanConflict):
        consume_approval_and_approve_plan(
            ledger, reference=approval.reference, plan_id=plan.plan_id, now=1101,
        )
    db.close()


def test_changed_plan_cannot_consume_approval():
    db, repo, ledger, plan = setup()
    approval = register_for(ledger, plan)
    changed = ProfessorPlan(
        plan.plan_id, "Different objective", plan.acceptance_criteria, plan.steps,
        state=PlanState.AWAITING_APPROVAL,
    )
    repo.db.execute(
        "UPDATE tenant_professor_plans SET plan_json=? WHERE tenant_id=? AND plan_id=?",
        (__import__("atlas_engine.plan_repository", fromlist=["_encode_plan"])._encode_plan(changed),
         ledger.principal.tenant_id, plan.plan_id),
    )
    repo.db.commit()
    with pytest.raises(ApprovalLedgerError):
        consume_approval_and_approve_plan(
            ledger, reference=approval.reference, plan_id=plan.plan_id, now=1100,
        )
    assert repo.db.execute(
        "SELECT 1 FROM professor_owner_approval_consumptions WHERE reference=?",
        (approval.reference,),
    ).fetchone() is None
    db.close()


def test_missing_plan_write_scope_is_denied():
    db, repo, ledger, plan = setup()
    limited = principal(frozenset({"owner:approve"}))
    restricted = TenantOwnerApprovalLedger(
        db, limited, configured_owner_issuer=ISSUER, configured_owner_subject=SUBJECT,
    )
    with pytest.raises(PermissionError):
        consume_approval_and_approve_plan(
            restricted, reference="professor-owner-approval:v1:bad", plan_id=plan.plan_id, now=1100,
        )
    db.close()



def test_step_metadata_tampering_blocks_approval_without_consuming_reference():
    db, repo, ledger, plan = setup()
    approval = register_for(ledger, plan)
    db.execute(
        """UPDATE tenant_professor_plan_steps SET capability=?
           WHERE tenant_id=? AND plan_id=? AND step_id=?""",
        ("untrusted.replacement", ledger.principal.tenant_id, plan.plan_id, "publish"),
    )
    db.commit()
    with pytest.raises(ApprovalLedgerError):
        consume_approval_and_approve_plan(
            ledger, reference=approval.reference, plan_id=plan.plan_id, now=1100,
        )
    assert db.execute(
        "SELECT 1 FROM professor_owner_approval_consumptions WHERE reference=?",
        (approval.reference,),
    ).fetchone() is None
    assert repo.get(plan.plan_id).state is PlanState.AWAITING_APPROVAL
    db.close()


def test_action_binding_digest_covers_structured_step_parameters():
    original = ProfessorPlan(
        "plan-input-binding", "Run a paper simulation", ("Record results",),
        (PlanStep(
            "paper", "trading.paper_backtest", "Backtest a spot pair",
            RiskClass.EXTERNAL_SIDE_EFFECT,
            input_parameters={"instrument_name": "BTC_USD", "count": 250},
        ),),
        state=PlanState.AWAITING_APPROVAL,
    )
    changed = ProfessorPlan(
        "plan-input-binding", "Run a paper simulation", ("Record results",),
        (PlanStep(
            "paper", "trading.paper_backtest", "Backtest a spot pair",
            RiskClass.EXTERNAL_SIDE_EFFECT,
            input_parameters={"instrument_name": "ETH_USD", "count": 250},
        ),),
        state=PlanState.AWAITING_APPROVAL,
    )
    original_binding = tenant_plan_approval_binding(original, "tenant-1")
    changed_binding = tenant_plan_approval_binding(changed, "tenant-1")
    assert original_binding["parameters"]["plan_sha256"] != changed_binding["parameters"]["plan_sha256"]
