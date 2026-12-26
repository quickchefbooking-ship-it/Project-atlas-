"""Bounded, read-only contract for the Professor cybersecurity specialist agent.

This module defines task admission and finding contracts only. It performs no
network access, shell execution, scanning, remediation, or model invocation.
The Professor remains the sole dispatcher and owner approval authority.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import re
from typing import FrozenSet


_AGENT_ID = "professor-cybersecurity-agent"
_ALLOWED_ANALYSIS_TYPES = frozenset({
    "repository-review",
    "dependency-review",
    "log-review",
    "security-posture-review",
})
_ALLOWED_CAPABILITIES = frozenset({
    "repository.read",
    "dependency-report.read",
    "log-fixture.read",
    "security-advisory.read",
})
_SEVERITIES = frozenset({"info", "low", "medium", "high", "critical"})
_CONFIDENCE = frozenset({"low", "medium", "high"})
_ASSET_ID = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,127}$")


class SecurityTaskDenied(PermissionError):
    """Raised when a security task exceeds the agent's fixed read-only policy."""


@dataclass(frozen=True)
class SecurityAgentPolicy:
    """Immutable v1 policy; disabled and read-only by construction."""

    enabled: bool = False
    execution_mode: str = "read_only"
    allow_external_network: bool = False
    allow_shell: bool = False
    allow_remediation: bool = False
    allow_permission_changes: bool = False
    max_runtime_seconds: int = 120
    max_input_bytes: int = 1_000_000

    def __post_init__(self) -> None:
        if self.execution_mode != "read_only":
            raise ValueError("Cybersecurity agent v1 supports read_only mode only.")
        if any((
            self.allow_external_network,
            self.allow_shell,
            self.allow_remediation,
            self.allow_permission_changes,
        )):
            raise ValueError("Cybersecurity agent v1 cannot enable execution capabilities.")
        if not isinstance(self.max_runtime_seconds, int) or not 1 <= self.max_runtime_seconds <= 600:
            raise ValueError("max_runtime_seconds must be between 1 and 600.")
        if not isinstance(self.max_input_bytes, int) or not 1 <= self.max_input_bytes <= 5_000_000:
            raise ValueError("max_input_bytes must be between 1 and 5,000,000.")


@dataclass(frozen=True)
class SecurityTaskEnvelope:
    """Professor-issued, explicitly scoped request; never an agent self-assignment."""

    task_id: str
    requested_by: str
    tenant_id: str
    purpose: str
    analysis_type: str
    asset_ids: tuple[str, ...]
    environment: str
    capabilities: FrozenSet[str]
    expires_at: datetime
    approval_reference: str


@dataclass(frozen=True)
class SecurityFinding:
    """Evidence-led advisory finding returned to the Professor for review."""

    finding_id: str
    task_id: str
    asset_id: str
    category: str
    severity: str
    confidence: str
    title: str
    impact: str
    evidence_reference: str
    method: str
    limitations: str
    recommended_remediation: str
    requires_human_approval: bool = True
    status: str = "observed"

    def __post_init__(self) -> None:
        for field in (
            "finding_id", "task_id", "asset_id", "category", "title",
            "impact", "evidence_reference", "method", "limitations",
            "recommended_remediation",
        ):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip() or len(value) > 2_000:
                raise ValueError(f"{field} must be non-empty and at most 2,000 characters.")
        if self.severity not in _SEVERITIES:
            raise ValueError("Unsupported finding severity.")
        if self.confidence not in _CONFIDENCE:
            raise ValueError("Unsupported finding confidence.")
        if self.status != "observed":
            raise ValueError("New agent findings must enter review as observed.")
        if self.requires_human_approval is not True:
            raise ValueError("Cybersecurity findings are advisory and require human review.")


class CybersecurityAgent:
    """Admission gate for a dedicated security worker; contains no execution tools."""

    agent_id = _AGENT_ID

    def __init__(self, policy: SecurityAgentPolicy | None = None):
        self.policy = policy or SecurityAgentPolicy()

    def admit(self, task: SecurityTaskEnvelope, *, allowed_asset_ids: FrozenSet[str]) -> None:
        if not self.policy.enabled:
            raise SecurityTaskDenied("Cybersecurity agent is disabled.")
        if not isinstance(task, SecurityTaskEnvelope):
            raise SecurityTaskDenied("A Professor-issued security task is required.")
        for value in (task.task_id, task.requested_by, task.tenant_id, task.purpose,
                      task.environment, task.approval_reference):
            if not isinstance(value, str) or not value.strip() or len(value) > 500:
                raise SecurityTaskDenied("Security task envelope is incomplete.")
        if task.requested_by != "professor":
            raise SecurityTaskDenied("Only THE PROFESSOR may dispatch security tasks.")
        if task.analysis_type not in _ALLOWED_ANALYSIS_TYPES:
            raise SecurityTaskDenied("Unsupported defensive analysis type.")
        if not isinstance(task.asset_ids, tuple) or not task.asset_ids:
            raise SecurityTaskDenied("An explicit asset allowlist is required.")
        if any(not isinstance(asset, str) or not _ASSET_ID.fullmatch(asset) for asset in task.asset_ids):
            raise SecurityTaskDenied("Malformed asset identifier.")
        if len(set(task.asset_ids)) != len(task.asset_ids):
            raise SecurityTaskDenied("Duplicate asset identifiers are not allowed.")
        if not isinstance(allowed_asset_ids, frozenset) or not set(task.asset_ids).issubset(allowed_asset_ids):
            raise SecurityTaskDenied("Task requests an asset outside the approved allowlist.")
        if not isinstance(task.capabilities, frozenset) or not task.capabilities:
            raise SecurityTaskDenied("Explicit read-only capabilities are required.")
        if not task.capabilities.issubset(_ALLOWED_CAPABILITIES):
            raise SecurityTaskDenied("Task requests a capability outside the v1 read-only policy.")
        if not isinstance(task.expires_at, datetime) or task.expires_at.tzinfo is None:
            raise SecurityTaskDenied("Task expiry must be timezone-aware.")
        if task.expires_at <= datetime.now(timezone.utc):
            raise SecurityTaskDenied("Security task has expired.")
        if not task.approval_reference.strip():
            raise SecurityTaskDenied("Professor approval reference is required.")
