import pytest

from atlas_engine.professor_improvement_cycle import (
    CycleStage, ImprovementCycle, ImprovementCycleError, ValidationStatus,
    attach_evidence, block_cycle, cancel_cycle, record_diagnosis,
    record_draft_pull_request, record_outcome, record_proposal,
    record_review, record_validation,
)


def proposed_cycle():
    cycle = ImprovementCycle("cycle-001")
    cycle = attach_evidence(cycle, "evidence:approved-bundle-7")
    cycle = record_diagnosis(cycle, "diagnosis:7")
    return record_proposal(cycle, "proposal:7")


def draft_cycle():
    return record_draft_pull_request(
        proposed_cycle(), branch_ref="branch:isolated",
        pull_request_ref="pull-request:draft-7",
    )


def test_cycle_requires_evidence_before_diagnosis_and_proposal():
    with pytest.raises(ImprovementCycleError):
        record_diagnosis(ImprovementCycle("cycle-1"), "diagnosis:1")


def test_cycle_happy_path_requires_exact_head_validation_and_independent_review():
    cycle = draft_cycle()
    cycle = record_validation(cycle, status=ValidationStatus.PASSED, evidence_ref="ci:exact-head-abc")
    assert cycle.stage is CycleStage.REVIEW
    cycle = record_review(cycle, reviewer_ref="owner:independent-reviewer", decision="approved")
    cycle = record_outcome(cycle, "outcome:accepted-7")
    assert cycle.stage is CycleStage.COMPLETE


@pytest.mark.parametrize("status", [ValidationStatus.FAILED, ValidationStatus.MISSING])
def test_failed_or_missing_validation_blocks_promotion(status):
    cycle = record_validation(draft_cycle(), status=status)
    assert cycle.stage is CycleStage.BLOCKED
    with pytest.raises(ImprovementCycleError):
        record_review(cycle, reviewer_ref="owner:reviewer", decision="approved")


def test_review_cannot_be_skipped():
    with pytest.raises(ImprovementCycleError):
        record_review(draft_cycle(), reviewer_ref="owner:reviewer", decision="approved")


def test_cycle_identity_cannot_review_its_own_proposal():
    cycle = record_validation(
        draft_cycle(), status=ValidationStatus.PASSED, evidence_ref="ci:sha",
    )
    with pytest.raises(ImprovementCycleError):
        record_review(cycle, reviewer_ref="cycle-001", decision="approved")


def test_rejected_review_records_outcome_but_does_not_complete():
    cycle = record_validation(
        draft_cycle(), status=ValidationStatus.PASSED, evidence_ref="ci:sha",
    )
    cycle = record_review(cycle, reviewer_ref="owner:reviewer", decision="rejected")
    cycle = record_outcome(cycle, "outcome:rejected-7")
    assert cycle.stage is CycleStage.BLOCKED


def test_cancel_and_block_are_explicit_terminal_paths():
    cancelled = cancel_cycle(ImprovementCycle("cycle-cancel"))
    assert cancelled.stage is CycleStage.CANCELLED
    blocked = block_cycle(ImprovementCycle("cycle-block"), "provider unavailable")
    assert blocked.stage is CycleStage.BLOCKED


def test_immutable_snapshots_do_not_mutate_prior_stage():
    original = ImprovementCycle("cycle-immutable")
    updated = attach_evidence(original, "evidence:approved")
    assert original.stage is CycleStage.OBSERVE
    assert original.evidence_ref is None
    assert updated.stage is CycleStage.DIAGNOSE


def test_invalid_or_unbounded_identifiers_are_rejected():
    with pytest.raises(ImprovementCycleError):
        ImprovementCycle(" ")
    with pytest.raises(ImprovementCycleError):
        attach_evidence(ImprovementCycle("cycle-limit"), "x" * 513)
