"""Deterministic dispatch planning for Professor; never dispatches work.

This layer converts a validated plan and persisted step outcomes into a
bounded, explainable list of next-step candidates. It performs no I/O, claims
no leases, invokes no handlers and cannot authorise external side effects.
"""
from __future__ import annotations

from dataclasses import dataclass

from .capability_registry import CapabilityRegistry
from .orchestration_coordinator import StepReadiness, preview_plan
from .plan_contract import PlanState, ProfessorPlan


@dataclass(frozen=True)
class DispatchCandidate:
    step_id: str
    capability: str
    capability_version: str
    risk: str
    timeout_seconds: int
    resource_budget: int


@dataclass(frozen=True)
class DispatchBlock:
    step_id: str
    reason: str


@dataclass(frozen=True)
class DispatchPreview:
    plan_id: str
    ordered_step_ids: tuple[str, ...]
    candidates: tuple[DispatchCandidate, ...]
    blocked: tuple[DispatchBlock, ...]
    remaining_resource_budget: int
    dispatch_performed: bool = False
    execution_enabled: bool = False


def preview_next_dispatch(
    plan: ProfessorPlan,
    registry: CapabilityRegistry,
    *,
    granted_scopes: frozenset[str] | set[str] | tuple[str, ...] = (),
    completed_step_ids: frozenset[str] | set[str] | tuple[str, ...] = (),
    failed_step_ids: frozenset[str] | set[str] | tuple[str, ...] = (),
    max_candidates: int = 1,
    resource_budget: int = 100,
) -> DispatchPreview:
    """Return deterministic next-step candidates within count/resource limits.

    Only READY/RUNNING plans can be considered. A candidate must be registered,
    structurally safe, scope-valid and have every dependency completed. Failed
    dependencies, approval-gated work and unknown capabilities fail closed.
    """
    if not isinstance(plan, ProfessorPlan):
        raise TypeError("A validated ProfessorPlan is required.")
    if not isinstance(registry, CapabilityRegistry):
        raise TypeError("A trusted CapabilityRegistry is required.")
    if plan.state not in {PlanState.READY, PlanState.RUNNING}:
        raise ValueError("Dispatch preview requires a READY or RUNNING plan.")
    if isinstance(max_candidates, bool) or not isinstance(max_candidates, int) or not 1 <= max_candidates <= 16:
        raise ValueError("max_candidates must be between 1 and 16.")
    if isinstance(resource_budget, bool) or not isinstance(resource_budget, int) or not 1 <= resource_budget <= 100:
        raise ValueError("resource_budget must be between 1 and 100.")

    for values, label in (
        (completed_step_ids, "completed_step_ids"),
        (failed_step_ids, "failed_step_ids"),
    ):
        if not isinstance(values, (set, frozenset, tuple, list)):
            raise ValueError(f"{label} must be a collection of step identifiers.")
        if any(not isinstance(item, str) or not item for item in values):
            raise ValueError(f"{label} must contain non-empty strings.")

    known = {step.step_id for step in plan.steps}
    completed = set(completed_step_ids)
    failed = set(failed_step_ids)
    if completed - known or failed - known:
        raise ValueError("Step outcomes contain an identifier outside this plan.")
    if completed & failed:
        raise ValueError("A step cannot be both completed and failed.")

    # The existing readiness engine deliberately accepts READY/APPROVED only.
    # RUNNING plans are previewed as an equivalent immutable READY snapshot.
    candidate_plan = plan
    if plan.state is PlanState.RUNNING:
        candidate_plan = ProfessorPlan(
            plan_id=plan.plan_id,
            objective=plan.objective,
            acceptance_criteria=plan.acceptance_criteria,
            steps=plan.steps,
            state=PlanState.READY,
            approval_reference=None,
        )
    readiness = preview_plan(
        candidate_plan, registry, granted_scopes=granted_scopes
    )
    readiness_by_id = {item.step_id: item for item in readiness.steps}
    step_by_id = {step.step_id: step for step in plan.steps}

    candidates: list[DispatchCandidate] = []
    blocked: list[DispatchBlock] = []
    remaining = resource_budget
    ordered = plan.topological_order()

    for step_id in ordered:
        if step_id in completed:
            continue
        step = step_by_id[step_id]
        if step_id in failed:
            blocked.append(DispatchBlock(step_id, "Step has a recorded failure; operator review is required."))
            continue
        failed_dependencies = sorted(set(step.depends_on) & failed)
        if failed_dependencies:
            blocked.append(DispatchBlock(
                step_id, "A dependency failed: " + ", ".join(failed_dependencies)
            ))
            continue
        pending_dependencies = sorted(set(step.depends_on) - completed)
        if pending_dependencies:
            blocked.append(DispatchBlock(
                step_id, "Waiting for dependencies: " + ", ".join(pending_dependencies)
            ))
            continue

        item = readiness_by_id[step_id]
        if item.readiness is not StepReadiness.STRUCTURALLY_READY:
            blocked.append(DispatchBlock(
                step_id, "; ".join(item.reasons) or item.readiness.value
            ))
            continue
        if len(candidates) >= max_candidates:
            blocked.append(DispatchBlock(step_id, "Candidate-count limit reached for this preview."))
            continue
        if step.resource_budget > remaining:
            blocked.append(DispatchBlock(step_id, "Insufficient remaining resource budget for this step."))
            continue
        if item.capability_version is None:
            blocked.append(DispatchBlock(step_id, "Capability version could not be resolved."))
            continue

        candidates.append(DispatchCandidate(
            step_id=step.step_id,
            capability=step.capability,
            capability_version=item.capability_version,
            risk=step.risk.value,
            timeout_seconds=step.timeout_seconds,
            resource_budget=step.resource_budget,
        ))
        remaining -= step.resource_budget

    return DispatchPreview(
        plan_id=plan.plan_id,
        ordered_step_ids=ordered,
        candidates=tuple(candidates),
        blocked=tuple(blocked),
        remaining_resource_budget=remaining,
        dispatch_performed=False,
        execution_enabled=False,
    )
