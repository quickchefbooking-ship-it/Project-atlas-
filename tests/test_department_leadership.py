import pytest

from atlas_engine.capability_registry import CapabilityRegistry
from atlas_engine.department_leadership import (
    DepartmentBossDefinition,
    DepartmentBossRegistry,
    build_default_department_boss_registry,
)
from atlas_engine.department_registry import (
    DepartmentDefinition,
    DepartmentRegistry,
    build_default_department_registry,
)
from atlas_engine.identity_policy import AuthorizationDenied, RequestPrincipal


def _principal(scopes):
    return RequestPrincipal(
        issuer="https://identity.example",
        subject="owner-1",
        tenant_id="tenant-a",
        membership_active=True,
        scopes=frozenset(scopes),
    )


def test_default_boss_directory_has_eight_distinct_department_heads():
    departments = build_default_department_registry(CapabilityRegistry())
    bosses = build_default_department_boss_registry(departments)

    assert len(bosses.list_bosses()) == 8
    assert {boss.department_id for boss in bosses.list_bosses()} == {
        "trading", "hospitality", "finance", "cybersecurity",
        "research", "media", "hr", "technology",
    }
    assert all(boss.reports_to == "professor" for boss in bosses.list_bosses())
    assert bosses.get("cybersecurity-boss").title == "Head of Cybersecurity"


def test_department_must_have_one_boss_and_boss_must_reference_known_department():
    departments = build_default_department_registry(CapabilityRegistry())
    with pytest.raises(ValueError, match="exactly one"):
        DepartmentBossRegistry(
            [
                DepartmentBossDefinition("one", "trading", "One", "Mandate", ("market-research",)),
                DepartmentBossDefinition("two", "trading", "Two", "Mandate", ("market-research",)),
            ],
            departments,
        )
    with pytest.raises(ValueError, match="unknown department"):
        DepartmentBossRegistry(
            [DepartmentBossDefinition("missing", "not-real", "Missing", "Mandate", ("research-brief",))],
            departments,
        )


def test_boss_cannot_report_to_another_department_or_claim_external_authority():
    with pytest.raises(ValueError, match="report directly"):
        DepartmentBossDefinition(
            "trading-boss", "trading", "Head of Trading", "Mandate",
            ("market-research",), reports_to="business-boss",
        )


def test_professor_can_create_proposal_only_delegation_when_scoped_and_enabled():
    department = DepartmentDefinition(
        module_id="trading",
        display_name="Trading",
        owner="Trading Department",
        lifecycle_state="active",
        data_classification="financial_confidential",
        required_scopes=("trading:read",),
    )
    departments = DepartmentRegistry([department], CapabilityRegistry())
    bosses = DepartmentBossRegistry(
        [
            DepartmentBossDefinition(
                "trading-boss", "trading", "Head of Trading", "Research and paper-trading oversight.",
                ("market-research", "paper-trading"),
            )
        ],
        departments,
    )
    order = bosses.delegate(
        principal=_principal({"professor:delegate", "trading:read"}),
        enabled_department_ids=("trading",),
        department_id="trading",
        task="Review BTC spot market conditions.",
        desired_outcome="Evidence-based market research note.",
        priority="high",
        work_type="market-research",
    )
    assert order.boss_id == "trading-boss"
    assert order.status == "proposed"
    assert order.execution_authorized is False
    assert order.external_actions_authorized is False
    assert order.tenant_id == "tenant-a"


def test_delegation_fails_closed_without_professor_scope_department_scope_or_enablement():
    department = DepartmentDefinition(
        module_id="trading",
        display_name="Trading",
        owner="Trading Department",
        lifecycle_state="active",
        data_classification="financial_confidential",
        required_scopes=("trading:read",),
    )
    departments = DepartmentRegistry([department], CapabilityRegistry())
    bosses = DepartmentBossRegistry(
        [DepartmentBossDefinition("trading-boss", "trading", "Head of Trading", "Mandate", ("market-research",))],
        departments,
    )
    with pytest.raises(AuthorizationDenied):
        bosses.delegate(
            principal=_principal({"trading:read"}),
            enabled_department_ids=("trading",),
            department_id="trading",
            task="Research BTC.",
            desired_outcome="Research note.",
            work_type="market-research",
        )
    with pytest.raises(AuthorizationDenied):
        bosses.delegate(
            principal=_principal({"professor:delegate"}),
            enabled_department_ids=("trading",),
            department_id="trading",
            task="Research BTC.",
            desired_outcome="Research note.",
            work_type="market-research",
        )
    with pytest.raises(AuthorizationDenied):
        bosses.delegate(
            principal=_principal({"professor:delegate", "trading:read"}),
            enabled_department_ids=(),
            department_id="trading",
            task="Research BTC.",
            desired_outcome="Research note.",
            work_type="market-research",
        )


def test_boss_rejects_unsupported_work_types_and_malformed_orders():
    department = DepartmentDefinition(
        module_id="trading", display_name="Trading", owner="Trading",
        lifecycle_state="active", required_scopes=("trading:read",),
    )
    bosses = DepartmentBossRegistry(
        [DepartmentBossDefinition("trading-boss", "trading", "Head", "Mandate", ("market-research",))],
        DepartmentRegistry([department], CapabilityRegistry()),
    )
    args = dict(
        principal=_principal({"professor:delegate", "trading:read"}),
        enabled_department_ids=("trading",),
        department_id="trading",
        task="Research BTC.",
        desired_outcome="Research note.",
        work_type="market-research",
    )
    with pytest.raises(AuthorizationDenied):
        bosses.delegate(**{**args, "work_type": "place-live-trade"})
    with pytest.raises(ValueError):
        bosses.delegate(**{**args, "priority": "immediate"})
