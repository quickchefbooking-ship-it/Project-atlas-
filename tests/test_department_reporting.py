import sqlite3

import pytest

from atlas_engine.department_reporting import (
    DepartmentProgressReport,
    TenantDepartmentReportRepository,
    initialize_department_report_schema,
)
from atlas_engine.tenant_department_delegations import (
    TenantDepartmentDelegationRepository,
    initialize_department_delegation_schema,
)
from atlas_engine.department_leadership import DelegationOrder
from atlas_engine.identity_policy import RequestPrincipal


def _principal(tenant="tenant-a"):
    return RequestPrincipal(
        "issuer", "owner", tenant, True,
        frozenset({"professor:chat", "professor:report", "professor:delegate"}),
    )


def _seed_delegation(db):
    initialize_department_delegation_schema(db)
    repo = TenantDepartmentDelegationRepository(db, _principal())
    return repo.create(DelegationOrder(
        boss_id="research-boss", department_id="research",
        task="Verify source claims", desired_outcome="Produce an evidence note",
        priority="normal", work_type="research-brief", tenant_id="tenant-a",
    ))


def test_department_reports_are_persisted_and_linked_to_the_correct_boss():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    delegation = _seed_delegation(db)
    initialize_department_report_schema(db)
    repo = TenantDepartmentReportRepository(db, _principal())
    saved = repo.create(DepartmentProgressReport(
        delegation_id=delegation["delegation_id"],
        state="in_progress",
        progress_percent=40,
        summary="Two primary sources reviewed; one remains outstanding.",
        evidence_refs=("https://example.org/source-a",),
        recommendations=("Verify the second source before concluding.",),
    ))
    assert saved["boss_id"] == "research-boss"
    assert saved["progress_percent"] == 40
    assert saved["evidence_refs"] == ["https://example.org/source-a"]
    assert repo.list_for_delegation(delegation["delegation_id"])[0]["report_id"] == saved["report_id"]
    assert repo.list_recent()[0]["report_id"] == saved["report_id"]


def test_department_report_cannot_reference_another_tenant_delegation():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    delegation = _seed_delegation(db)
    initialize_department_report_schema(db)
    other = TenantDepartmentReportRepository(db, _principal("tenant-b"))
    with pytest.raises(ValueError):
        other.create(DepartmentProgressReport(
            delegation_id=delegation["delegation_id"],
            state="in_progress", progress_percent=10, summary="Cross-tenant attempt",
        ))


def test_department_report_contract_rejects_invalid_progress_and_blocked_without_blocker():
    with pytest.raises(ValueError):
        DepartmentProgressReport(
            delegation_id="d1", state="completed", progress_percent=99, summary="Not complete"
        )
    with pytest.raises(ValueError):
        DepartmentProgressReport(
            delegation_id="d1", state="blocked", progress_percent=20, summary="Blocked"
        )


def test_department_report_ledger_is_append_only():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    delegation = _seed_delegation(db)
    initialize_department_report_schema(db)
    repo = TenantDepartmentReportRepository(db, _principal())
    report = repo.create(DepartmentProgressReport(
        delegation_id=delegation["delegation_id"],
        state="queued", progress_percent=0, summary="Awaiting work.",
    ))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE tenant_department_reports SET summary='changed' WHERE report_id=?",
                   (report["report_id"],))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("DELETE FROM tenant_department_reports WHERE report_id=?",
                   (report["report_id"],))
