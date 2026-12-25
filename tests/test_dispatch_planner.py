import pytest

from atlas_engine.capability_registry import CapabilityDefinition, CapabilityRegistry
from atlas_engine.dispatch_planner import preview_next_dispatch
from atlas_engine.plan_contract import PlanState, PlanStep, ProfessorPlan, RiskClass


def _capability(name="research.lookup", risk="read_only", scopes=()):
    schema = {"type": "object", "properties": {}, "additionalProperties": False}
    return CapabilityDefinition(
        name=name, version="1", risk_class=risk,
        input_schema=schema, output_schema=schema,
        required_scopes=tuple(scopes),
        approval_required=risk in {"external_write", "privileged"},
    )


def _plan(steps, state=PlanState.READY):
    return ProfessorPlan(
        plan_id="dispatch-preview-test",
        objective="Prepare a bounded research result",
        acceptance_criteria=("Return validated findings",),
        steps=tuple(steps),
        state=state,
    )


def test_dispatch_preview_selects_only_dependency_ready_steps_in_stable_order():
    plan = _plan([
        PlanStep("second", "research.lookup", "Second lookup", RiskClass.READ_ONLY,
                 depends_on=("first",), resource_budget=2),
        PlanStep("first", "research.lookup", "First lookup", RiskClass.READ_ONLY,
                 resource_budget=3),
        PlanStep("independent", "research.lookup", "Independent lookup", RiskClass.READ_ONLY,
                 resource_budget=1),
    ])
    result = preview_next_dispatch(
        plan, CapabilityRegistry([_capability()]),
        completed_step_ids={"first"}, max_candidates=2, resource_budget=4,
    )
    assert [item.step_id for item in result.candidates] == ["independent", "second"]
    assert result.remaining_resource_budget == 1
    assert result.dispatch_performed is False
    assert result.execution_enabled is False


def test_pending_dependency_blocks_dependent_step():
    plan = _plan([
        PlanStep("first", "research.lookup", "First", RiskClass.READ_ONLY),
        PlanStep("second", "research.lookup", "Second", RiskClass.READ_ONLY,
                 depends_on=("first",)),
    ])
    result = preview_next_dispatch(plan, CapabilityRegistry([_capability()]))
    assert [item.step_id for item in result.candidates] == ["first"]
    assert any(item.step_id == "second" and "Waiting for dependencies" in item.reason
               for item in result.blocked)


def test_failed_dependency_blocks_dependants_without_retry():
    plan = _plan([
        PlanStep("first", "research.lookup", "First", RiskClass.READ_ONLY),
        PlanStep("second", "research.lookup", "Second", RiskClass.READ_ONLY,
                 depends_on=("first",)),
    ])
    result = preview_next_dispatch(
        plan, CapabilityRegistry([_capability()]), failed_step_ids={"first"}
    )
    assert result.candidates == ()
    assert any(item.step_id == "second" and "dependency failed" in item.reason
               for item in result.blocked)


def test_scope_and_capability_policy_remain_fail_closed():
    plan = _plan([
        PlanStep("lookup", "research.lookup", "Lookup", RiskClass.READ_ONLY,
                 required_scopes=("research:read",)),
    ])
    result = preview_next_dispatch(
        plan, CapabilityRegistry([_capability(scopes=("research:read",))])
    )
    assert result.candidates == ()
    assert "Caller lacks scopes" in result.blocked[0].reason


def test_external_write_never_becomes_dispatch_candidate():
    plan = _plan([
        PlanStep("publish", "social.publish", "Publish", RiskClass.EXTERNAL_SIDE_EFFECT,
                 required_scopes=("social:publish",)),
    ])
    registry = CapabilityRegistry([
        _capability("social.publish", "external_write", ("social:publish",))
    ])
    result = preview_next_dispatch(
        plan, registry, granted_scopes={"social:publish"}
    )
    assert result.candidates == ()
    assert "approval" in result.blocked[0].reason.lower()
    assert result.execution_enabled is False


def test_running_plan_is_previewed_without_mutation():
    plan = _plan([
        PlanStep("lookup", "research.lookup", "Lookup", RiskClass.READ_ONLY),
    ], state=PlanState.RUNNING)
    result = preview_next_dispatch(plan, CapabilityRegistry([_capability()]))
    assert [item.step_id for item in result.candidates] == ["lookup"]
    assert plan.state is PlanState.RUNNING
    assert result.dispatch_performed is False


@pytest.mark.parametrize("kwargs", [
    {"max_candidates": 0},
    {"max_candidates": 17},
    {"resource_budget": 0},
    {"resource_budget": 101},
])
def test_dispatch_limits_are_bounded(kwargs):
    plan = _plan([
        PlanStep("lookup", "research.lookup", "Lookup", RiskClass.READ_ONLY),
    ])
    with pytest.raises(ValueError):
        preview_next_dispatch(plan, CapabilityRegistry([_capability()]), **kwargs)


def test_outcomes_must_belong_to_plan_and_cannot_conflict():
    plan = _plan([
        PlanStep("lookup", "research.lookup", "Lookup", RiskClass.READ_ONLY),
    ])
    registry = CapabilityRegistry([_capability()])
    with pytest.raises(ValueError, match="outside this plan"):
        preview_next_dispatch(plan, registry, completed_step_ids={"foreign"})
    with pytest.raises(ValueError, match="both completed and failed"):
        preview_next_dispatch(plan, registry, completed_step_ids={"lookup"},
                              failed_step_ids={"lookup"})


def test_non_runnable_plan_states_are_rejected():
    plan = _plan([
        PlanStep("lookup", "research.lookup", "Lookup", RiskClass.READ_ONLY),
    ], state=PlanState.APPROVED)
    with pytest.raises(ValueError, match="READY or RUNNING"):
        preview_next_dispatch(plan, CapabilityRegistry([_capability()]))


def test_outcome_collections_reject_strings_and_non_string_identifiers():
    plan = _plan([
        PlanStep("lookup", "research.lookup", "Lookup", RiskClass.READ_ONLY),
    ])
    registry = CapabilityRegistry([_capability()])
    with pytest.raises(ValueError, match="collection"):
        preview_next_dispatch(plan, registry, completed_step_ids="lookup")
    with pytest.raises(ValueError, match="non-empty strings"):
        preview_next_dispatch(plan, registry, failed_step_ids={1})
