import pytest
from pydantic import ValidationError

from app import TenantPlanStepInput
from atlas_engine.plan_contract import RiskClass


def test_tenant_plan_step_api_accepts_structured_parameters():
    item = TenantPlanStepInput.model_validate({
        "step_id": "paper-run",
        "capability": "trading.paper_backtest",
        "objective": "Run a spot paper backtest",
        "risk": "draft_creation",
        "required_scopes": ["trading:paper"],
        "capability_version": "1.0.0",
        "input_parameters": {
            "instrument_name": "BTC_USD",
            "timeframe": "1h",
            "count": 250,
            "initial_cash": 1000,
        },
    })
    assert item.risk is RiskClass.DRAFT_CREATION
    assert item.input_parameters["instrument_name"] == "BTC_USD"


def test_tenant_plan_step_api_rejects_unknown_top_level_fields():
    with pytest.raises(ValidationError):
        TenantPlanStepInput.model_validate({
            "step_id": "paper-run",
            "capability": "trading.paper_backtest",
            "objective": "Run a spot paper backtest",
            "risk": "draft_creation",
            "untrusted_handler": "python code",
        })
