from datetime import datetime, timedelta, timezone

import pytest

from atlas_engine.cybersecurity_agent import (
    CybersecurityAgent,
    SecurityAgentPolicy,
    SecurityFinding,
    SecurityTaskDenied,
    SecurityTaskEnvelope,
)


def task(**changes):
    values = {
        "task_id": "sec-task-1",
        "requested_by": "professor",
        "tenant_id": "tenant-a",
        "purpose": "Review the owned AtlasOnePro repository dependency report.",
        "analysis_type": "dependency-review",
        "asset_ids": ("atlasonepro-repository",),
        "environment": "development",
        "capabilities": frozenset({"dependency-report.read"}),
        "expires_at": datetime.now(timezone.utc) + timedelta(minutes=5),
        "approval_reference": "owner-approval-123",
    }
    values.update(changes)
    return SecurityTaskEnvelope(**values)


def enabled_agent():
    return CybersecurityAgent(SecurityAgentPolicy(enabled=True))


def test_agent_is_disabled_by_default():
    agent = CybersecurityAgent()
    assert agent.policy.enabled is False
    with pytest.raises(SecurityTaskDenied, match="disabled"):
        agent.admit(task(), allowed_asset_ids=frozenset({"atlasonepro-repository"}))


def test_explicit_scoped_professor_task_is_admitted():
    enabled_agent().admit(
        task(),
        allowed_asset_ids=frozenset({"atlasonepro-repository"}),
    )


@pytest.mark.parametrize("changes", [
    {"requested_by": "security-agent"},
    {"analysis_type": "external-network-scan"},
    {"asset_ids": ("unapproved-host",)},
    {"capabilities": frozenset({"shell.execute"})},
    {"capabilities": frozenset({"network.scan"})},
    {"expires_at": datetime.now(timezone.utc) - timedelta(seconds=1)},
    {"approval_reference": ""},
    {"asset_ids": ()},
    {"asset_ids": ("../outside",)},
])
def test_agent_rejects_out_of_policy_tasks(changes):
    with pytest.raises(SecurityTaskDenied):
        enabled_agent().admit(
            task(**changes),
            allowed_asset_ids=frozenset({"atlasonepro-repository"}),
        )


def test_policy_cannot_enable_network_shell_remediation_or_permission_changes():
    with pytest.raises(ValueError):
        SecurityAgentPolicy(enabled=True, allow_shell=True)
    with pytest.raises(ValueError):
        SecurityAgentPolicy(enabled=True, allow_external_network=True)
    with pytest.raises(ValueError):
        SecurityAgentPolicy(enabled=True, allow_remediation=True)
    with pytest.raises(ValueError):
        SecurityAgentPolicy(enabled=True, allow_permission_changes=True)
    with pytest.raises(ValueError):
        SecurityAgentPolicy(enabled=True, execution_mode="autonomous")


def test_task_expiry_must_be_timezone_aware():
    with pytest.raises(SecurityTaskDenied, match="timezone-aware"):
        enabled_agent().admit(
            task(expires_at=datetime.now()),
            allowed_asset_ids=frozenset({"atlasonepro-repository"}),
        )


def test_findings_are_advisory_and_require_human_review():
    finding = SecurityFinding(
        finding_id="finding-1",
        task_id="sec-task-1",
        asset_id="atlasonepro-repository",
        category="dependency",
        severity="medium",
        confidence="high",
        title="Outdated dependency detected",
        impact="A dependency version may contain a known vulnerability.",
        evidence_reference="dependency-report.json:package-17",
        method="Deterministic version/advisory comparison",
        limitations="The report snapshot may be stale.",
        recommended_remediation="Review the advisory and prepare a tested update.",
    )
    assert finding.requires_human_approval is True
    assert finding.status == "observed"


def test_finding_cannot_claim_automatic_approval_or_invalid_severity():
    values = dict(
        finding_id="finding-1",
        task_id="sec-task-1",
        asset_id="atlasonepro-repository",
        category="dependency",
        severity="medium",
        confidence="high",
        title="Finding",
        impact="Impact",
        evidence_reference="report:1",
        method="Static review",
        limitations="Snapshot only",
        recommended_remediation="Review manually",
    )
    with pytest.raises(ValueError, match="human review"):
        SecurityFinding(**values, requires_human_approval=False)
    with pytest.raises(ValueError, match="severity"):
        SecurityFinding(**{**values, "severity": "catastrophic"})
