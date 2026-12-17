from types import SimpleNamespace

import pytest

from atlas_engine.professor_cycle_lifecycle import (
    LifecycleTransitionError,
    apply_transition,
    replay_cycle,
)
from atlas_engine.professor_improvement_cycle import CycleStage, ImprovementCycle


def event(sequence, event_type, payload):
    return SimpleNamespace(sequence=sequence, event_type=event_type, payload=payload)


def test_replay_requires_ordered_evidence_diagnosis_proposal_branch_and_validation():
    history = [
        event(1, "evidence_attached", {"evidence_ref": "evidence-1"}),
        event(2, "diagnosis_recorded", {"diagnosis_ref": "diagnosis-1"}),
        event(3, "proposal_recorded", {"proposal_ref": "proposal-1"}),
        event(4, "draft_pull_request_recorded", {
            "branch_ref": "branch-1", "pull_request_ref": "pr-1"
        }),
        event(5, "validation_recorded", {
            "status": "passed", "validation_ref": "exact-head-checks-1"
        }),
    ]
    cycle = replay_cycle("cycle-1", history)
    assert cycle.stage is CycleStage.REVIEW
    assert cycle.validation_ref == "exact-head-checks-1"
    assert cycle.pull_request_ref == "pr-1"


def test_out_of_order_transition_is_rejected():
    with pytest.raises(LifecycleTransitionError):
        apply_transition(
            ImprovementCycle("cycle-1"),
            "proposal_recorded",
            {"proposal_ref": "proposal-1"},
        )


def test_failed_or_missing_validation_blocks_cycle():
    cycle = replay_cycle("cycle-1", [
        event(1, "evidence_attached", {"evidence_ref": "e1"}),
        event(2, "diagnosis_recorded", {"diagnosis_ref": "d1"}),
        event(3, "proposal_recorded", {"proposal_ref": "p1"}),
        event(4, "draft_pull_request_recorded", {"branch_ref": "b1", "pull_request_ref": "pr1"}),
        event(5, "validation_recorded", {"status": "missing", "validation_ref": None}),
    ])
    assert cycle.stage is CycleStage.BLOCKED
    assert cycle.validation.value == "missing"


def test_unknown_event_type_and_extra_payload_fields_fail_closed():
    with pytest.raises(LifecycleTransitionError):
        apply_transition(ImprovementCycle("cycle-1"), "approved", {})
    with pytest.raises(LifecycleTransitionError):
        apply_transition(
            ImprovementCycle("cycle-1"),
            "evidence_attached",
            {"evidence_ref": "e1", "owner": "attacker"},
        )


def test_replay_rejects_non_contiguous_event_sequence():
    with pytest.raises(LifecycleTransitionError):
        replay_cycle("cycle-1", [
            event(2, "evidence_attached", {"evidence_ref": "e1"}),
        ])


def test_terminal_cycle_cannot_accept_another_transition():
    cycle = replay_cycle("cycle-1", [
        event(1, "cycle_cancelled", {}),
    ])
    assert cycle.stage is CycleStage.CANCELLED
    with pytest.raises(LifecycleTransitionError):
        apply_transition(cycle, "cycle_cancelled", {})
