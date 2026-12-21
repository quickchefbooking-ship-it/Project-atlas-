import pytest

import atlas_engine.capability_runtime as runtime_module
from atlas_engine.capability_runtime import CapabilityExecutionError, build_default_capability_runtime
from atlas_engine.orchestration_coordinator import StepReadiness, preview_plan
from atlas_engine.paper_backtest import BacktestResult
from atlas_engine.plan_contract import PlanStep, ProfessorPlan, RiskClass
from atlas_engine.research import Candle


def plan_with_step(step):
    return ProfessorPlan(
        "paper-plan", "Run a public spot paper backtest",
        ("Return a reproducible historical simulation",), (step,),
    ).mark_ready()


def paper_input():
    return {
        "instrument_name": "BTC_USD",
        "timeframe": "1h",
        "count": 22,
        "initial_cash": 1_000.0,
    }


def sample_candles():
    return [
        Candle(1_700_000_000 + i * 3600, 100 + i, 102 + i, 99 + i, 101 + i, 10)
        for i in range(22)
    ]


def empty_result():
    return BacktestResult(
        initial_cash=1_000, final_equity=1_000,
        total_return_fraction=0, max_drawdown_fraction=0,
        trade_count=0, winning_trades=0, losing_trades=0,
        win_rate_fraction=0, gross_pnl=0, fees_paid=0, net_pnl=0,
        trades=(), equity_curve=(), execution_enabled=False,
    )


def test_trading_paper_capability_is_registered_with_scoped_local_computation():
    runtime = build_default_capability_runtime()
    definition = runtime.registry.get("trading.paper_backtest.run", "1.0.0")
    assert definition is not None
    assert definition.risk_class == "local_computation"
    assert definition.required_scopes == ("trading:paper",)
    assert definition.side_effects is False
    assert definition.approval_required is False

    step = PlanStep(
        "paper", definition.name, "Backtest BTC/USD", RiskClass.LOCAL_COMPUTATION,
        required_scopes=("trading:paper",), capability_version="1.0.0",
        input_parameters=paper_input(),
    )
    ready = preview_plan(
        plan_with_step(step), runtime.registry, granted_scopes={"trading:paper"}
    )
    assert ready.steps[0].readiness is StepReadiness.STRUCTURALLY_READY
    assert ready.execution_enabled is False


def test_trading_paper_capability_requires_explicit_structured_parameters_and_scope():
    runtime = build_default_capability_runtime()
    definition = runtime.registry.get("trading.paper_backtest.run", "1.0.0")
    step = PlanStep(
        "paper", definition.name, "Backtest BTC/USD", RiskClass.LOCAL_COMPUTATION,
        required_scopes=("trading:paper",), capability_version="1.0.0",
    )
    missing_inputs = preview_plan(
        plan_with_step(step), runtime.registry, granted_scopes={"trading:paper"}
    )
    assert missing_inputs.steps[0].readiness is StepReadiness.BLOCKED_INPUT_MISMATCH

    valid_step = PlanStep(
        "paper", definition.name, "Backtest BTC/USD", RiskClass.LOCAL_COMPUTATION,
        required_scopes=("trading:paper",), capability_version="1.0.0",
        input_parameters=paper_input(),
    )
    missing_scope = preview_plan(plan_with_step(valid_step), runtime.registry, granted_scopes=())
    assert missing_scope.steps[0].readiness is StepReadiness.BLOCKED_SCOPE_MISMATCH


def test_trading_paper_handler_uses_only_public_market_data_and_returns_no_execution(monkeypatch):
    calls = {}

    class FakeProvider:
        def __init__(self, *, timeout_seconds):
            calls["timeout_seconds"] = timeout_seconds

        def fetch_completed_candles(self, **kwargs):
            calls["market_data_request"] = kwargs
            return sample_candles()

    def fake_backtest(candles, *, initial_cash, config, expected_interval_seconds):
        calls["backtest"] = {
            "candle_count": len(candles),
            "initial_cash": initial_cash,
            "expected_interval_seconds": expected_interval_seconds,
        }
        return empty_result()

    monkeypatch.setattr(runtime_module, "CryptoComExchangePublicMarketData", FakeProvider)
    monkeypatch.setattr(runtime_module, "run_spot_paper_backtest", fake_backtest)
    runtime = build_default_capability_runtime()
    result = runtime.execute(
        "trading.paper_backtest.run", "1.0.0", paper_input(), timeout_seconds=20
    )
    assert result["execution_enabled"] is False
    assert result["source"] == "crypto.com-exchange-public"
    assert result["instrument_name"] == "BTC_USD"
    assert result["candle_count"] == 22
    assert len(result["candles_sha256"]) == 64
    assert result["trade_count"] == 0
    assert calls["timeout_seconds"] == 4.0
    assert calls["market_data_request"]["instrument_name"] == "BTC_USD"
    assert calls["backtest"]["expected_interval_seconds"] == 3600


def test_trading_paper_handler_rejects_invalid_input_before_network(monkeypatch):
    called = False

    class FakeProvider:
        def __init__(self, **kwargs):
            nonlocal called
            called = True

    monkeypatch.setattr(runtime_module, "CryptoComExchangePublicMarketData", FakeProvider)
    runtime = build_default_capability_runtime()
    invalid = paper_input()
    invalid["count"] = 201
    with pytest.raises(ValueError, match="schema validation"):
        runtime.execute("trading.paper_backtest.run", "1.0.0", invalid)
    assert called is False
