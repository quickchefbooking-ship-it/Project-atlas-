"""Fail-closed lifecycle contract for Professor's self-improvement cycles.

This module deliberately coordinates state only. It does not run code, call
models, create branches, approve changes, schedule work, or perform I/O.
Those capabilities must be supplied by separately authorized services.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum


MAX_CYCLE_ID = 128
MAX_REFERENCE = 512
MAX_REASON = 1_000


class ImprovementCycleError(ValueError):
    """An improvement-cycle transition or record is invalid."""


class CycleStage(str, Enum):
    OBSERVE = "observe"
    DIAGNOSE = "diagnose"
    PROPOSE = "propose"
    BRANCH = "branch"
    VALIDATE = "validate"
    REVIEW = "review"
    RECORD = "record"
    COMPLETE = "complete"
    BLOCKED = "blocked"
    CANCELLED = "cancelled"


class ValidationStatus(str, Enum):
    NOT_RUN = "not_run"
    PASSED = "passed"
    FAILED = "failed"
    MISSING = "missing"


@dataclass(frozen=True)
class ImprovementCycle:
    """Immutable snapshot; callers persist snapshots in an append-only store."""

    cycle_id: str
    stage: CycleStage = CycleStage.OBSERVE
    evidence_ref: str | None = None
    diagnosis_ref: str | None = None
    proposal_ref: str | None = None
    branch_ref: str | None = None
    pull_request_ref: str | None = None
    validation: ValidationStatus = ValidationStatus.NOT_RUN
    validation_ref: str | None = None
    reviewer_ref: str | None = None
    review_decision: str | None = None
    outcome_ref: str | None = None
    blocked_reason: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.cycle_id, str) or not self.cycle_id.strip() or len(self.cycle_id) > MAX_CYCLE_ID:
            raise ImprovementCycleError("cycle_id must be a non-empty bounded string.")
        for name in (
            "evidence_ref", "diagnosis_ref", "proposal_ref", "branch_ref",
            "pull_request_ref", "validation_ref", "reviewer_ref",
            "outcome_ref", "blocked_reason",
        ):
            value = getattr(self, name)
            if value is not None and (
                not isinstance(value, str) or not value.strip() or len(value) > MAX_REFERENCE
            ):
                raise ImprovementCycleError(f"{name} must be a non-empty bounded string when supplied.")
        if self.blocked_reason is not None and len(self.blocked_reason) > MAX_REASON:
            raise ImprovementCycleError("blocked_reason exceeds its limit.")
        if not isinstance(self.stage, CycleStage):
            raise ImprovementCycleError("stage must be a CycleStage.")
        if not isinstance(self.validation, ValidationStatus):
            raise ImprovementCycleError("validation must be a ValidationStatus.")
        if self.review_decision not in {None, "approved", "rejected"}:
            raise ImprovementCycleError("review_decision must be approved or rejected.")
        if self.stage in {CycleStage.COMPLETE, CycleStage.REVIEW, CycleStage.RECORD}:
            if self.validation is not ValidationStatus.PASSED:
                raise ImprovementCycleError("Review and completion require passed validation.")
        if self.stage is CycleStage.COMPLETE and (
            self.review_decision != "approved" or not self.outcome_ref
        ):
            raise ImprovementCycleError("Completion requires independent approval and a recorded outcome.")
        if self.stage is CycleStage.BRANCH and not self.proposal_ref:
            raise ImprovementCycleError("A branch cannot be created before a proposal exists.")
        if self.stage in {CycleStage.VALIDATE, CycleStage.REVIEW, CycleStage.RECORD, CycleStage.COMPLETE}:
            if not self.pull_request_ref:
                raise ImprovementCycleError("Validation and later stages require a draft pull-request reference.")
        if self.stage is CycleStage.REVIEW and not self.validation_ref:
            raise ImprovementCycleError("Review requires an exact-head validation evidence reference.")
        if self.stage is CycleStage.RECORD and self.review_decision not in {"approved", "rejected"}:
            raise ImprovementCycleError("Outcome recording requires a final independent review decision.")
        if self.stage is CycleStage.BLOCKED and not self.blocked_reason:
            raise ImprovementCycleError("Blocked cycles require a reason.")
        if self.stage is CycleStage.CANCELLED and self.blocked_reason is not None:
            raise ImprovementCycleError("Cancelled cycles do not use blocked_reason.")


def attach_evidence(cycle: ImprovementCycle, evidence_ref: str) -> ImprovementCycle:
    _require_stage(cycle, CycleStage.OBSERVE)
    return replace(cycle, evidence_ref=_bounded(evidence_ref, "evidence_ref"), stage=CycleStage.DIAGNOSE)


def record_diagnosis(cycle: ImprovementCycle, diagnosis_ref: str) -> ImprovementCycle:
    _require_stage(cycle, CycleStage.DIAGNOSE)
    if not cycle.evidence_ref:
        raise ImprovementCycleError("Diagnosis requires recorded evidence.")
    return replace(cycle, diagnosis_ref=_bounded(diagnosis_ref, "diagnosis_ref"), stage=CycleStage.PROPOSE)


def record_proposal(cycle: ImprovementCycle, proposal_ref: str) -> ImprovementCycle:
    _require_stage(cycle, CycleStage.PROPOSE)
    if not cycle.diagnosis_ref:
        raise ImprovementCycleError("A proposal requires a recorded diagnosis.")
    return replace(cycle, proposal_ref=_bounded(proposal_ref, "proposal_ref"), stage=CycleStage.BRANCH)


def record_draft_pull_request(cycle: ImprovementCycle, *, branch_ref: str, pull_request_ref: str) -> ImprovementCycle:
    _require_stage(cycle, CycleStage.BRANCH)
    if not cycle.proposal_ref:
        raise ImprovementCycleError("A draft branch requires a proposal.")
    return replace(
        cycle,
        branch_ref=_bounded(branch_ref, "branch_ref"),
        pull_request_ref=_bounded(pull_request_ref, "pull_request_ref"),
        stage=CycleStage.VALIDATE,
    )


def record_validation(
    cycle: ImprovementCycle,
    *,
    status: ValidationStatus,
    evidence_ref: str | None = None,
) -> ImprovementCycle:
    _require_stage(cycle, CycleStage.VALIDATE)
    if not isinstance(status, ValidationStatus):
        raise ImprovementCycleError("A recognized validation status is required.")
    if status is ValidationStatus.PASSED and not evidence_ref:
        raise ImprovementCycleError("Passing validation requires exact-head evidence.")
    if status is not ValidationStatus.PASSED:
        return replace(
            cycle, validation=status,
            validation_ref=_bounded(evidence_ref, "evidence_ref") if evidence_ref else None,
            stage=CycleStage.BLOCKED,
            blocked_reason="Validation failed or required checks are missing; promotion is blocked.",
        )
    return replace(
        cycle, validation=status,
        validation_ref=_bounded(evidence_ref, "evidence_ref"),
        stage=CycleStage.REVIEW,
    )


def record_review(
    cycle: ImprovementCycle,
    *,
    reviewer_ref: str,
    decision: str,
) -> ImprovementCycle:
    _require_stage(cycle, CycleStage.REVIEW)
    if not reviewer_ref or not isinstance(reviewer_ref, str):
        raise ImprovementCycleError("An independent reviewer reference is required.")
    if reviewer_ref == cycle.cycle_id:
        raise ImprovementCycleError("Cycle identity cannot act as reviewer identity.")
    if decision not in {"approved", "rejected"}:
        raise ImprovementCycleError("Review decision must be approved or rejected.")
    return replace(
        cycle,
        reviewer_ref=_bounded(reviewer_ref, "reviewer_ref"),
        review_decision=decision,
        stage=CycleStage.RECORD,
    )


def record_outcome(cycle: ImprovementCycle, outcome_ref: str) -> ImprovementCycle:
    _require_stage(cycle, CycleStage.RECORD)
    if cycle.review_decision not in {"approved", "rejected"}:
        raise ImprovementCycleError("A final independent review is required.")
    return replace(
        cycle,
        outcome_ref=_bounded(outcome_ref, "outcome_ref"),
        stage=CycleStage.COMPLETE if cycle.review_decision == "approved" else CycleStage.BLOCKED,
        blocked_reason=None if cycle.review_decision == "approved" else "Proposal was rejected by independent review.",
    )


def block_cycle(cycle: ImprovementCycle, reason: str) -> ImprovementCycle:
    if cycle.stage in {CycleStage.COMPLETE, CycleStage.CANCELLED, CycleStage.BLOCKED}:
        raise ImprovementCycleError("Terminal cycles cannot be blocked again.")
    return replace(cycle, stage=CycleStage.BLOCKED, blocked_reason=_bounded(reason, "reason", MAX_REASON))


def cancel_cycle(cycle: ImprovementCycle) -> ImprovementCycle:
    if cycle.stage in {CycleStage.COMPLETE, CycleStage.CANCELLED}:
        raise ImprovementCycleError("Completed or cancelled cycles cannot be cancelled again.")
    return replace(cycle, stage=CycleStage.CANCELLED, blocked_reason=None)


def _require_stage(cycle: ImprovementCycle, expected: CycleStage) -> None:
    if not isinstance(cycle, ImprovementCycle):
        raise TypeError("An ImprovementCycle is required.")
    if cycle.stage is not expected:
        raise ImprovementCycleError(f"Expected stage {expected.value}; found {cycle.stage.value}.")


def _bounded(value: str, name: str, limit: int = MAX_REFERENCE) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ImprovementCycleError(f"{name} must be a non-empty bounded string.")
    return value.strip()
