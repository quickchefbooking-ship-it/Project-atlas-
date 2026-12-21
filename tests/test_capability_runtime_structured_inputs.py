import pytest

from atlas_engine.capability_runtime import CapabilityExecutionError, build_default_capability_runtime
from atlas_engine.plan_contract import PlanStep, RiskClass


def test_runtime_passes_schema_validated_structured_parameters():
    runtime = build_default_capability_runtime()
    step = PlanStep(
        "calculate", "math.calculate", "Calculate a value",
        RiskClass.LOCAL_COMPUTATION,
        input_parameters={"expression": "1 + 2"},
    )
    assert runtime.input_for_step(step, "1.0.0") == {"expression": "1 + 2"}


def test_runtime_rejects_structured_parameters_that_do_not_match_schema():
    runtime = build_default_capability_runtime()
    step = PlanStep(
        "calculate", "math.calculate", "Calculate a value",
        RiskClass.LOCAL_COMPUTATION,
        input_parameters={"expression": 123},
    )
    with pytest.raises(CapabilityExecutionError, match="schema validation"):
        runtime.input_for_step(step, "1.0.0")


def test_runtime_preserves_legacy_safe_objective_mapping():
    runtime = build_default_capability_runtime()
    step = PlanStep(
        "calculate", "math.calculate", "1 + 2",
        RiskClass.LOCAL_COMPUTATION,
    )
    assert runtime.input_for_step(step, "1.0.0") == {"expression": "1 + 2"}
