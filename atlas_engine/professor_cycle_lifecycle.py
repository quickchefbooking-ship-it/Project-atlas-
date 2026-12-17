"""Deterministic replay and transition validation for Professor improvement cycles.

This layer accepts only lifecycle transitions and delegates all state rules to
the pure improvement-cycle contract. It performs no external actions.
"""
from __future__ import annotations

from dataclasses import asdict
from enum import Enum
from typing import Any

from .professor_improvement_cycle import (
    CycleStage,
    ImprovementCycle,
    ImprovementCycleError,
    ValidationStatus,
    attach_evidence,
    block_cycle,
    cancel_cycle,
    record_diagnosis,
    record_draft_pull_request,
    record_proposal,
    record_validation,
)

EVENT_EVIDENCE = "evidence_attached"
EVENT_DIAGNOSIS = "diagnosis_recorded"
EVENT_PROPOSAL = "proposal_recorded"
EVENT_DRAFT_PR = "draft_pull_request_recorded"
EVENT_VALIDATION = "validation_recorded"
EVENT_BLOCKED = "cycle_blocked"
EVENT_CANCELLED = "cycle_cancelled"

ALLOWED_EVENTS = frozenset({
    EVENT_EVIDENCE, EVENT_DIAGNOSIS, EVENT_PROPOSAL, EVENT_DRAFT_PR,
    EVENT_VALIDATION, EVENT_BLOCKED, EVENT_CANCELLED,
})


class LifecycleTransitionError(ValueError):
    """An event is not a valid next transition for the persisted cycle."""


def replay_cycle(cycle_id: str, events: list[Any]) -> ImprovementCycle:
    """Rebuild state from the ordered append-only event history."""
    cycle = ImprovementCycle(cycle_id=cycle_id)
    expected_sequence = 1
    for event in events:
        sequence = event.sequence if hasattr(event, "sequence") else event["sequence"]
        event_type = event.event_type if hasattr(event, "event_type") else event["event_type"]
        payload = event.payload if hasattr(event, "payload") else event["payload"]
        if sequence != expected_sequence:
            raise LifecycleTransitionError("Cycle event history is not contiguous.")
        cycle = apply_transition(cycle, event_type, payload)
        expected_sequence += 1
    return cycle


def apply_transition(cycle: ImprovementCycle, event_type: str, payload: dict[str, Any]) -> ImprovementCycle:
    if event_type not in ALLOWED_EVENTS or not isinstance(payload, dict):
        raise LifecycleTransitionError("Unsupported lifecycle event.")
    try:
        if event_type == EVENT_EVIDENCE:
            _keys(payload, {"evidence_ref"})
            return attach_evidence(cycle, payload["evidence_ref"])
        if event_type == EVENT_DIAGNOSIS:
            _keys(payload, {"diagnosis_ref"})
            return record_diagnosis(cycle, payload["diagnosis_ref"])
        if event_type == EVENT_PROPOSAL:
            _keys(payload, {"proposal_ref"})
            return record_proposal(cycle, payload["proposal_ref"])
        if event_type == EVENT_DRAFT_PR:
            _keys(payload, {"branch_ref", "pull_request_ref"})
            return record_draft_pull_request(
                cycle, branch_ref=payload["branch_ref"],
                pull_request_ref=payload["pull_request_ref"],
            )
        if event_type == EVENT_VALIDATION:
            _keys(payload, {"status", "validation_ref"})
            status = ValidationStatus(payload["status"])
            return record_validation(cycle, status=status, evidence_ref=payload["validation_ref"])
        if event_type == EVENT_BLOCKED:
            _keys(payload, {"reason"})
            return block_cycle(cycle, payload["reason"])
        if event_type == EVENT_CANCELLED:
            _keys(payload, set())
            return cancel_cycle(cycle)
    except (KeyError, TypeError, ValueError) as exc:
        raise LifecycleTransitionError(str(exc)) from None
    raise LifecycleTransitionError("Unsupported lifecycle event.")


def _keys(payload: dict[str, Any], expected: set[str]) -> None:
    if set(payload) != expected:
        raise LifecycleTransitionError("Lifecycle event payload fields do not match the transition contract.")
