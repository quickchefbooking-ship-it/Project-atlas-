import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

import app as app_module
from atlas_engine.capability_runtime import (
    CapabilityExecutionError,
    build_default_capability_runtime,
)
from atlas_engine.http_identity import VerifiedIdentityService
from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.oidc_contract import OIDCProviderConfig, VerifiedTokenClaims
from atlas_engine.professor_paper_trading import (
    PAPER_PREFLIGHT_CAPABILITY,
    PAPER_PREFLIGHT_VERSION,
    build_paper_preflight_definition,
)
from atlas_engine.professor_strategy_review import (
    TenantStrategyReviewRepository,
    initialize_tenant_strategy_review_schema,
)
from atlas_engine.professor_strategy_workshop import (
    AdaptiveStrategySpecification,
    ProfessorStrategyCandidate,
)
from atlas_engine.tenant_membership import SQLiteMembershipRegistry


ISSUER = "https://identity.paper-preflight.test/"
CONFIG = OIDCProviderConfig(
    issuer=ISSUER,
    audience="atlas-api",
    jwks_uri=ISSUER + ".well-known/jwks.json",
    allowed_algorithms=frozenset({"RS256"}),
)
BASE_SCOPES = frozenset({
    "plans:read", "plans:write", "plans:execute",
    "steps:read", "steps:claim", "steps:heartbeat", "steps:complete",
    "strategies:propose", "strategies:read", "strategies:review",
    "trading:paper",
})


class SubjectVerifier:
    def __init__(self):
        self.subject = "owner-a"

    def verify(self, _token):
        now = int(time.time())
        return VerifiedTokenClaims(
            issuer=ISSUER,
            subject=self.subject,
            audiences=("atlas-api",),
            expires_at=now + 300,
            not_before=now - 10,
            roles=(),
        )


def _candidate() -> ProfessorStrategyCandidate:
    return ProfessorStrategyCandidate(
        candidate_version="professor-strategy-proposal-v2",
        name="Synthetic reviewed candidate",
        hypothesis="Synthetic test hypothesis only.",
        market_scope=("crypto",),
        timeframes=("1h",),
        entry_hypotheses=("Synthetic entry hypothesis.",),
        exit_hypotheses=("Synthetic exit hypothesis.",),
        risk_controls=("Synthetic risk control.",),
        evaluation_plan=("Synthetic evaluation.",),
        failure_modes=("Synthetic failure mode.",),
        data_requirements=("Synthetic data requirement.",),
        assumptions=("Synthetic assumption.",),
        evidence_citations=(),
        professor_provider="offline-fixture",
        professor_model="fixture-v1",
        strategy_specification=AdaptiveStrategySpecification(),
    )


def _approved_candidate(connection, tenant_id="tenant-a"):
    owner = RequestPrincipal(
        ISSUER, "owner-a", tenant_id, True, BASE_SCOPES
    )
    reviewer = RequestPrincipal(
        ISSUER, "reviewer-a", tenant_id, True, BASE_SCOPES
    )
    proposed = TenantStrategyReviewRepository(connection, owner).propose(_candidate())
    TenantStrategyReviewRepository(connection, reviewer).review(
        proposed.candidate_id, decision="approved", rationale="Synthetic approval fixture."
    )
    return proposed.candidate_id


def _setup_app(monkeypatch, tmp_path):
    from atlas_engine import storage

    monkeypatch.setattr(storage, "DB_PATH", str(tmp_path / "core.sqlite"))
    storage.init_db()
    tenant_path = str(tmp_path / "tenant.sqlite")
    membership_path = str(tmp_path / "members.sqlite")
    monkeypatch.setenv("ATLAS_TENANT_DATA_DB_PATH", tenant_path)
    monkeypatch.setenv("ATLAS_MEMBERSHIP_DB_PATH", membership_path)
    monkeypatch.setenv("ATLAS_CAPABILITY_EXECUTION_ENABLED", "true")
    for name in (
        "ATLAS_OIDC_ISSUER", "ATLAS_OIDC_AUDIENCE",
        "ATLAS_OIDC_JWKS_URI", "ATLAS_OIDC_ALLOWED_ALGORITHMS",
    ):
        monkeypatch.delenv(name, raising=False)
    # Keep the in-process test from consulting any configured reasoning provider.
    monkeypatch.setattr(app_module, "load_provider_from_environment", lambda: None)

    memberships = SQLiteMembershipRegistry(membership_path)
    memberships.initialize()
    memberships.create_tenant("tenant-a", "Tenant A")
    memberships.create_tenant("tenant-b", "Tenant B")
    memberships.provision_membership(ISSUER, "owner-a", "tenant-a", BASE_SCOPES)
    memberships.provision_membership(ISSUER, "reviewer-a", "tenant-a", BASE_SCOPES)
    memberships.provision_membership(ISSUER, "owner-b", "tenant-b", BASE_SCOPES)
    memberships.provision_membership(
        ISSUER, "no-paper-scope", "tenant-a", BASE_SCOPES - {"trading:paper"}
    )

    client = TestClient(app_module.app)
    client.__enter__()
    verifier = SubjectVerifier()
    app_module.app.state.identity_service = VerifiedIdentityService(
        CONFIG, verifier, memberships
    )
    app_module.app.state.tenant_capability_runtime = build_default_capability_runtime()
    app_module.app.state.tenant_capability_registry = (
        app_module.app.state.tenant_capability_runtime.registry
    )
    connection = sqlite3.connect(tenant_path)
    connection.row_factory = sqlite3.Row
    initialize_tenant_strategy_review_schema(connection)
    connection.commit()
    connection.close()
    return client, verifier, tenant_path


def _plan_payload(candidate_id, *, instrument="BTC_USDT", timeframe="1h", count=100, cash=1000):
    return {
        "objective": "Validate a supervised paper strategy request.",
        "acceptance_criteria": ["Return a fail-closed preflight result."],
        "steps": [{
            "step_id": "paper-preflight",
            "capability": PAPER_PREFLIGHT_CAPABILITY,
            "capability_version": PAPER_PREFLIGHT_VERSION,
            "objective": "Preflight the approved paper strategy.",
            "risk": "read_only",
            "required_scopes": ["strategies:read", "trading:paper"],
            "input_parameters": {
                "candidate_id": candidate_id,
                "instrument_name": instrument,
                "timeframe": timeframe,
                "candle_count": count,
                "starting_cash": cash,
            },
        }],
    }


def _new_plan(client, headers, candidate_id, **input_changes):
    response = client.post(
        "/professor/tenant/plans",
        headers=headers,
        json=_plan_payload(candidate_id, **input_changes),
    )
    assert response.status_code == 201, response.text
    return response.json()["plan_id"]


def test_preflight_contract_requires_scoped_bounded_structured_inputs():
    definition = build_paper_preflight_definition()
    assert definition.requires_structured_input is True
    assert definition.required_scopes == ("strategies:read", "trading:paper")
    valid = {
        "candidate_id": "candidate-1",
        "instrument_name": "BTC_USDT",
        "timeframe": "1h",
        "candle_count": 100,
        "starting_cash": 1000,
    }
    definition.validate_input(valid)
    for invalid in (
        {**valid, "candle_count": 501},
        {**valid, "candle_count": 21},
        {**valid, "instrument_name": "BTC/USDT"},
        {**valid, "timeframe": "3m"},
        {**valid, "starting_cash": 0},
        {**valid, "client_tenant_id": "tenant-a"},
    ):
        with pytest.raises(ValueError):
            definition.validate_input(invalid)


def test_preflight_returns_approved_candidate_without_market_or_ledger_side_effects(
    monkeypatch, tmp_path
):
    import atlas_trading.crypto_com_exchange_market_data as market_data
    import atlas_trading.crypto_com_app_readonly as private_account
    import atlas_trading.paper_ledger as paper_ledger
    import atlas_trading.paper_runner as paper_runner

    calls = []

    def forbidden_call(name):
        def fail(*args, **kwargs):
            calls.append(name)
            raise AssertionError(f"preflight must not call {name}")
        return fail

    monkeypatch.setattr(
        market_data.CryptoComExchangePublicMarketData,
        "list_spot_instruments",
        forbidden_call("public_instrument_metadata"),
    )
    monkeypatch.setattr(
        market_data.CryptoComExchangePublicMarketData,
        "fetch_completed_candles",
        forbidden_call("public_candles"),
    )
    monkeypatch.setattr(
        private_account.CryptoComAppReadOnlyClient,
        "_get",
        forbidden_call("private_app_account_api"),
    )
    monkeypatch.setattr(
        paper_runner,
        "run_crypto_spot_paper_backtest",
        forbidden_call("paper_runner"),
    )
    monkeypatch.setattr(
        paper_ledger, "initialize_paper_ledger", forbidden_call("paper_ledger_init")
    )
    monkeypatch.setattr(
        paper_ledger, "record_paper_backtest", forbidden_call("paper_ledger_write")
    )

    db_path = tmp_path / "tenant.sqlite"
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    initialize_tenant_strategy_review_schema(connection)
    candidate_id = _approved_candidate(connection)
    principal = RequestPrincipal(ISSUER, "owner-a", "tenant-a", True, BASE_SCOPES)
    runtime = build_default_capability_runtime()
    result = runtime.execute(
        PAPER_PREFLIGHT_CAPABILITY,
        PAPER_PREFLIGHT_VERSION,
        {
            "candidate_id": candidate_id,
            "instrument_name": "BTC_USDT",
            "timeframe": "1h",
            "candle_count": 100,
            "starting_cash": 1000,
        },
        context={"principal": principal, "connection": connection},
    )

    assert result["status"] == "blocked"
    assert result["candidate_approved"] is True
    assert len(result["candidate_sha256"]) == 64
    assert result["reason_code"] == "strategy_mapping_unavailable"
    assert result["market_data_requested"] is False
    assert result["simulation_started"] is False
    assert result["ledger_written"] is False
    assert result["paper_only"] is True
    assert result["execution_enabled"] is False
    assert calls == []
    assert connection.execute(
        "SELECT name FROM sqlite_master WHERE name LIKE 'atlas_paper_%'"
    ).fetchall() == []
    connection.close()


def test_preflight_rejects_pending_rejected_cross_tenant_or_missing_context(tmp_path):
    connection = sqlite3.connect(tmp_path / "tenant.sqlite")
    connection.row_factory = sqlite3.Row
    initialize_tenant_strategy_review_schema(connection)
    owner = RequestPrincipal(ISSUER, "owner-a", "tenant-a", True, BASE_SCOPES)
    pending = TenantStrategyReviewRepository(connection, owner).propose(_candidate())
    rejected = TenantStrategyReviewRepository(connection, owner).propose(_candidate())
    reviewer = RequestPrincipal(
        ISSUER, "reviewer-a", "tenant-a", True, BASE_SCOPES
    )
    TenantStrategyReviewRepository(connection, reviewer).review(
        rejected.candidate_id,
        decision="rejected",
        rationale="Synthetic rejection fixture.",
    )
    runtime = build_default_capability_runtime()
    payload = {
        "candidate_id": pending.candidate_id,
        "instrument_name": "BTC_USDT",
        "timeframe": "1h",
        "candle_count": 100,
        "starting_cash": 1000,
    }

    with pytest.raises(CapabilityExecutionError):
        runtime.execute(
            PAPER_PREFLIGHT_CAPABILITY,
            PAPER_PREFLIGHT_VERSION,
            payload,
            context={"principal": owner, "connection": connection},
        )
    with pytest.raises(CapabilityExecutionError):
        runtime.execute(
            PAPER_PREFLIGHT_CAPABILITY,
            PAPER_PREFLIGHT_VERSION,
            {**payload, "candidate_id": rejected.candidate_id},
            context={"principal": owner, "connection": connection},
        )
    no_paper_scope = RequestPrincipal(
        ISSUER, "owner-a", "tenant-a", True,
        frozenset({"strategies:read"}),
    )
    with pytest.raises(CapabilityExecutionError):
        runtime.execute(
            PAPER_PREFLIGHT_CAPABILITY,
            PAPER_PREFLIGHT_VERSION,
            {**payload, "candidate_id": rejected.candidate_id},
            context={"principal": no_paper_scope, "connection": connection},
        )
    other_tenant = RequestPrincipal(ISSUER, "owner-b", "tenant-b", True, BASE_SCOPES)
    with pytest.raises(CapabilityExecutionError):
        runtime.execute(
            PAPER_PREFLIGHT_CAPABILITY,
            PAPER_PREFLIGHT_VERSION,
            payload,
            context={"principal": other_tenant, "connection": connection},
        )
    other_owner = RequestPrincipal(ISSUER, "owner-b", "tenant-a", True, BASE_SCOPES)
    with pytest.raises(CapabilityExecutionError):
        runtime.execute(
            PAPER_PREFLIGHT_CAPABILITY,
            PAPER_PREFLIGHT_VERSION,
            payload,
            context={"principal": other_owner, "connection": connection},
        )
    with pytest.raises(CapabilityExecutionError):
        runtime.execute(PAPER_PREFLIGHT_CAPABILITY, PAPER_PREFLIGHT_VERSION, payload)
    connection.close()


def test_plan_preflight_is_authenticated_and_persists_structured_input_safely(
    monkeypatch, tmp_path
):
    client, verifier, tenant_path = _setup_app(monkeypatch, tmp_path)
    try:
        denied = client.post(
            "/professor/tenant/plans",
            json=_plan_payload("candidate-1"),
        )
        assert denied.status_code == 401

        connection = sqlite3.connect(tenant_path)
        connection.row_factory = sqlite3.Row
        candidate_id = _approved_candidate(connection)
        connection.close()
        headers = {"Authorization": "Bearer test-token"}
        plan_id = _new_plan(client, headers, candidate_id)

        prepared = client.post(
            f"/professor/tenant/plans/{plan_id}/prepare", headers=headers
        )
        assert prepared.status_code == 200
        assert prepared.json()["state"] == "ready"

        executed = client.post(
            f"/professor/tenant/plans/{plan_id}/execute-next", headers=headers
        )
        assert executed.status_code == 200
        result = executed.json()["result"]
        assert result["status"] == "blocked"
        assert result["candidate_id"] == candidate_id
        assert result["execution_enabled"] is False
        assert result["paper_only"] is True
        assert executed.json()["execution_enabled"] is False
        assert app_module.app.state.capability_execution_enabled is True
        connection = sqlite3.connect(tenant_path)
        assert connection.execute(
            "SELECT name FROM sqlite_master WHERE name LIKE 'atlas_paper_%'"
        ).fetchall() == []
        connection.close()
    finally:
        client.__exit__(None, None, None)


def test_missing_trading_scope_and_invalid_request_never_prepare(monkeypatch, tmp_path):
    client, verifier, tenant_path = _setup_app(monkeypatch, tmp_path)
    try:
        connection = sqlite3.connect(tenant_path)
        connection.row_factory = sqlite3.Row
        candidate_id = _approved_candidate(connection)
        connection.close()
        headers = {"Authorization": "Bearer test-token"}
        verifier.subject = "no-paper-scope"
        plan_id = _new_plan(client, headers, candidate_id)

        no_scope = client.post(
            f"/professor/tenant/plans/{plan_id}/prepare", headers=headers
        )
        assert no_scope.status_code == 200
        assert no_scope.json()["status"] == "blocked"
        assert no_scope.json()["readiness"]["steps"][0]["readiness"] == "blocked_scope_mismatch"

        verifier.subject = "owner-a"
        invalid_plan_id = _new_plan(client, headers, candidate_id, count=501)
        invalid = client.post(
            f"/professor/tenant/plans/{invalid_plan_id}/prepare", headers=headers
        )
        assert invalid.status_code == 200
        assert invalid.json()["status"] == "blocked"
        assert invalid.json()["readiness"]["steps"][0]["readiness"] == "blocked_input_mismatch"
    finally:
        client.__exit__(None, None, None)


def test_cross_tenant_candidate_is_not_visible_through_preflight(monkeypatch, tmp_path):
    client, verifier, tenant_path = _setup_app(monkeypatch, tmp_path)
    try:
        connection = sqlite3.connect(tenant_path)
        connection.row_factory = sqlite3.Row
        candidate_id = _approved_candidate(connection)
        connection.close()

        verifier.subject = "owner-b"
        headers = {"Authorization": "Bearer test-token"}
        plan_id = _new_plan(client, headers, candidate_id)
        prepared = client.post(
            f"/professor/tenant/plans/{plan_id}/prepare", headers=headers
        )
        assert prepared.status_code == 200
        assert prepared.json()["state"] == "ready"

        response = client.post(
            f"/professor/tenant/plans/{plan_id}/execute-next", headers=headers
        )
        assert response.status_code == 200
        assert response.json()["status"] == "failed"
        assert response.json()["error_code"] == "capability_execution_failed"
        assert candidate_id not in response.text
    finally:
        client.__exit__(None, None, None)
