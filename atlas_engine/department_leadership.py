"""Department-boss command layer for THE PROFESSOR.

Bosses are trusted department leadership definitions, not autonomous agents.
The Professor can create bounded delegation orders; this module never invokes
models, plugins, network services, external systems, or department capabilities.
"""
from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

from .department_registry import DepartmentRegistry
from .identity_policy import (
    AuthorizationDenied,
    RequestPrincipal,
    authorize_tenant_resource,
)

_PRIORITIES = frozenset({"low", "normal", "high", "urgent"})
_MAX_TASK_CHARS = 4_000
_MAX_OUTCOME_CHARS = 1_000


@dataclass(frozen=True)
class DepartmentBossDefinition:
    """Named accountable lead for one department."""

    boss_id: str
    department_id: str
    title: str
    mandate: str
    permitted_work_types: tuple[str, ...]
    reports_to: str = "professor"

    def __post_init__(self) -> None:
        for field_name in ("boss_id", "department_id", "title", "mandate", "reports_to"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} is required.")
            object.__setattr__(self, field_name, value.strip())
        if len(self.boss_id) > 80 or len(self.title) > 120:
            raise ValueError("Boss identity and title exceed their length limits.")
        if len(self.mandate) > 1_000:
            raise ValueError("Boss mandate must not exceed 1,000 characters.")
        if not isinstance(self.permitted_work_types, (tuple, list)) or not self.permitted_work_types:
            raise ValueError("Each boss must have at least one permitted work type.")
        normalized = tuple(sorted(set(self.permitted_work_types)))
        if any(not isinstance(item, str) or not item.strip() or len(item) > 80 for item in normalized):
            raise ValueError("Permitted work types must be short non-empty strings.")
        object.__setattr__(self, "permitted_work_types", normalized)
        if self.reports_to != "professor":
            raise ValueError("Department bosses must report directly to THE PROFESSOR.")


@dataclass(frozen=True)
class DelegationOrder:
    """A reviewable instruction envelope; not an executed task."""

    boss_id: str
    department_id: str
    task: str
    desired_outcome: str
    priority: str
    work_type: str
    tenant_id: str
    status: str = "proposed"
    execution_authorized: bool = False
    external_actions_authorized: bool = False


class DepartmentBossRegistry:
    """Immutable boss directory tied to the trusted department catalogue."""

    def __init__(
        self,
        definitions: tuple[DepartmentBossDefinition, ...] | list[DepartmentBossDefinition],
        departments: DepartmentRegistry,
    ) -> None:
        if not isinstance(departments, DepartmentRegistry):
            raise ValueError("A trusted department registry is required.")
        if not isinstance(definitions, (tuple, list)):
            raise ValueError("Boss definitions must be a list or tuple.")
        indexed: dict[str, DepartmentBossDefinition] = {}
        seen_departments: set[str] = set()
        for definition in definitions:
            if not isinstance(definition, DepartmentBossDefinition):
                raise ValueError("Boss registry accepts validated definitions only.")
            if definition.boss_id in indexed:
                raise ValueError("Duplicate boss ID.")
            if definition.department_id in seen_departments:
                raise ValueError("Each department must have exactly one accountable boss.")
            if departments.get(definition.department_id) is None:
                raise ValueError("Boss references an unknown department.")
            indexed[definition.boss_id] = definition
            seen_departments.add(definition.department_id)
        self._definitions: Mapping[str, DepartmentBossDefinition] = MappingProxyType(indexed)
        self._departments = departments

    def get(self, boss_id: str) -> DepartmentBossDefinition | None:
        return self._definitions.get(boss_id)

    def list_bosses(self) -> tuple[DepartmentBossDefinition, ...]:
        return tuple(self._definitions[key] for key in sorted(self._definitions))

    def boss_for_department(self, department_id: str) -> DepartmentBossDefinition | None:
        return next(
            (boss for boss in self._definitions.values() if boss.department_id == department_id),
            None,
        )

    def delegate(
        self,
        *,
        principal: RequestPrincipal,
        enabled_department_ids: tuple[str, ...] | list[str],
        department_id: str,
        task: str,
        desired_outcome: str,
        priority: str = "normal",
        work_type: str,
    ) -> DelegationOrder:
        """Create a bounded order from the Professor to a department boss.

        The caller must supply a verified principal and trusted tenant
        configuration. Orders are proposals only and cannot trigger execution.
        """
        if not isinstance(principal, RequestPrincipal):
            raise AuthorizationDenied("Verified Professor principal required.")
        if not isinstance(task, str) or not task.strip() or len(task) > _MAX_TASK_CHARS:
            raise ValueError("Task must contain 1 to 4,000 characters.")
        if not isinstance(desired_outcome, str) or not desired_outcome.strip() or len(desired_outcome) > _MAX_OUTCOME_CHARS:
            raise ValueError("Desired outcome must contain 1 to 1,000 characters.")
        if priority not in _PRIORITIES:
            raise ValueError("Unsupported delegation priority.")
        if not isinstance(work_type, str) or not work_type.strip():
            raise ValueError("A work type is required.")

        authorize_tenant_resource(
            principal,
            principal.tenant_id,
            ("professor:delegate",),
        )
        department = self._departments.authorize(
            principal,
            department_id,
            enabled_department_ids,
        )
        boss = self.boss_for_department(department.module_id)
        if boss is None or work_type not in boss.permitted_work_types:
            raise AuthorizationDenied("No authorised department boss accepts this work type.")

        return DelegationOrder(
            boss_id=boss.boss_id,
            department_id=boss.department_id,
            task=task.strip(),
            desired_outcome=desired_outcome.strip(),
            priority=priority,
            work_type=work_type,
            tenant_id=principal.tenant_id,
        )


def build_default_department_boss_registry(
    departments: DepartmentRegistry,
) -> DepartmentBossRegistry:
    """Create the eight initial accountable department leaders."""
    definitions = (
        DepartmentBossDefinition(
            boss_id="trading-boss",
            department_id="trading",
            title="Head of Trading",
            mandate="Market research, strategy evaluation, risk controls and paper-trading oversight.",
            permitted_work_types=("market-research", "strategy-review", "paper-trading", "risk-report"),
        ),
        DepartmentBossDefinition(
            boss_id="quickchef-boss",
            department_id="hospitality",
            title="Head of QuickChef Operations",
            mandate="Chef onboarding, booking operations, customer workflows and service quality.",
            permitted_work_types=("booking-operations", "chef-operations", "product-review", "service-report"),
        ),
        DepartmentBossDefinition(
            boss_id="business-boss",
            department_id="finance",
            title="Head of Business Operations",
            mandate="Business planning, budgets, finance reporting and operating performance.",
            permitted_work_types=("business-plan", "budget-review", "cashflow-report", "operations-review"),
        ),
        DepartmentBossDefinition(
            boss_id="cybersecurity-boss",
            department_id="cybersecurity",
            title="Head of Cybersecurity",
            mandate="Security posture, vulnerability triage, defensive monitoring and incident readiness.",
            permitted_work_types=("security-review", "vulnerability-triage", "incident-readiness", "security-report"),
        ),
        DepartmentBossDefinition(
            boss_id="research-boss",
            department_id="research",
            title="Head of Research and Intelligence",
            mandate="Evidence gathering, source verification, structured analysis and intelligence briefs.",
            permitted_work_types=("research-brief", "source-check", "evidence-review", "intelligence-report"),
        ),
        DepartmentBossDefinition(
            boss_id="marketing-boss",
            department_id="media",
            title="Head of Marketing and Media",
            mandate="Marketing strategy, campaign planning, creative production and performance reviews.",
            permitted_work_types=("campaign-plan", "content-draft", "creative-review", "marketing-report"),
        ),
        DepartmentBossDefinition(
            boss_id="hr-admin-boss",
            department_id="hr",
            title="Head of HR and Administration",
            mandate="People operations, onboarding, training, records and administrative workflows.",
            permitted_work_types=("hr-review", "onboarding-plan", "training-plan", "admin-report"),
        ),
        DepartmentBossDefinition(
            boss_id="technology-boss",
            department_id="technology",
            title="Head of Technology and Engineering",
            mandate="Software architecture, engineering delivery, testing, infrastructure and release readiness.",
            permitted_work_types=("engineering-task", "architecture-review", "test-plan", "release-review"),
        ),
    )
    return DepartmentBossRegistry(definitions, departments)
