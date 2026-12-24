"""Deterministic, append-only department progress reporting contracts."""
from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass
from typing import Any

from .identity_policy import RequestPrincipal, authorize_tenant_resource


_REPORT_STATES = frozenset({"queued", "in_progress", "blocked", "completed", "needs_review"})


@dataclass(frozen=True)
class DepartmentProgressReport:
    delegation_id: str
    state: str
    progress_percent: int
    summary: str
    evidence_refs: tuple[str, ...] = ()
    blockers: tuple[str, ...] = ()
    recommendations: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for field_name in ("delegation_id", "summary"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} is required.")
        if len(self.delegation_id) > 64 or len(self.summary) > 4000:
            raise ValueError("Report identifiers or summary exceed their length limits.")
        if self.state not in _REPORT_STATES:
            raise ValueError("Unsupported department report state.")
        if isinstance(self.progress_percent, bool) or not isinstance(self.progress_percent, int) or not 0 <= self.progress_percent <= 100:
            raise ValueError("progress_percent must be an integer from 0 to 100.")
        if self.state == "completed" and self.progress_percent != 100:
            raise ValueError("Completed reports must have 100 percent progress.")
        if self.state == "blocked" and not self.blockers:
            raise ValueError("Blocked reports must include at least one blocker.")
        for field_name in ("evidence_refs", "blockers", "recommendations"):
            values = getattr(self, field_name)
            if not isinstance(values, (tuple, list)) or len(values) > 32:
                raise ValueError(f"{field_name} must contain at most 32 entries.")
            normalized = tuple(values)
            if any(not isinstance(item, str) or not item.strip() or len(item) > 1000 for item in normalized):
                raise ValueError(f"{field_name} entries must be non-empty strings up to 1,000 characters.")
            object.__setattr__(self, field_name, normalized)


def initialize_department_report_schema(db: sqlite3.Connection) -> None:
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS tenant_department_reports (
      tenant_id TEXT NOT NULL,
      report_id TEXT NOT NULL,
      delegation_id TEXT NOT NULL,
      boss_id TEXT NOT NULL,
      state TEXT NOT NULL CHECK(state IN ('queued','in_progress','blocked','completed','needs_review')),
      progress_percent INTEGER NOT NULL CHECK(progress_percent BETWEEN 0 AND 100),
      summary TEXT NOT NULL,
      evidence_refs_json TEXT NOT NULL,
      blockers_json TEXT NOT NULL,
      recommendations_json TEXT NOT NULL,
      created_by_issuer TEXT NOT NULL,
      created_by_subject TEXT NOT NULL,
      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY(tenant_id,report_id),
      FOREIGN KEY(tenant_id,delegation_id)
        REFERENCES tenant_department_delegations(tenant_id,delegation_id) ON DELETE RESTRICT
    );
    CREATE INDEX IF NOT EXISTS idx_department_reports_tenant_delegation
      ON tenant_department_reports(tenant_id,delegation_id,created_at DESC);
    CREATE TRIGGER IF NOT EXISTS department_reports_no_update
      BEFORE UPDATE ON tenant_department_reports BEGIN
      SELECT RAISE(ABORT,'department reports are append-only');
    END;
    CREATE TRIGGER IF NOT EXISTS department_reports_no_delete
      BEFORE DELETE ON tenant_department_reports BEGIN
      SELECT RAISE(ABORT,'department reports are append-only');
    END;
    """)


class TenantDepartmentReportRepository:
    """Tenant-filtered append-only reports, linked to the originating delegation."""

    def __init__(self, db: sqlite3.Connection, principal: RequestPrincipal):
        if not isinstance(db, sqlite3.Connection):
            raise TypeError("A caller-owned SQLite connection is required.")
        if not isinstance(principal, RequestPrincipal):
            raise TypeError("A verified RequestPrincipal is required.")
        self.db = db
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.principal = principal
        initialize_department_report_schema(db)

    def create(self, report: DepartmentProgressReport) -> dict[str, Any]:
        tenant_id = self.principal.tenant_id
        authorize_tenant_resource(self.principal, tenant_id, ("professor:report",))
        if not isinstance(report, DepartmentProgressReport):
            raise TypeError("A validated DepartmentProgressReport is required.")
        row = self.db.execute("""
          SELECT boss_id FROM tenant_department_delegations
          WHERE tenant_id=? AND delegation_id=?
        """, (tenant_id, report.delegation_id)).fetchone()
        if row is None:
            raise ValueError("A report must reference a delegation in the verified tenant.")
        report_id = str(uuid.uuid4())
        values = {
            "evidence_refs": list(report.evidence_refs),
            "blockers": list(report.blockers),
            "recommendations": list(report.recommendations),
        }
        with self.db:
            self.db.execute("""
              INSERT INTO tenant_department_reports
                (tenant_id,report_id,delegation_id,boss_id,state,progress_percent,
                 summary,evidence_refs_json,blockers_json,recommendations_json,
                 created_by_issuer,created_by_subject)
              VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                tenant_id, report_id, report.delegation_id, row["boss_id"],
                report.state, report.progress_percent, report.summary,
                json.dumps(values["evidence_refs"], ensure_ascii=False),
                json.dumps(values["blockers"], ensure_ascii=False),
                json.dumps(values["recommendations"], ensure_ascii=False),
                self.principal.issuer, self.principal.subject,
            ))
        return self.get(report_id)

    def get(self, report_id: str) -> dict[str, Any]:
        tenant_id = self.principal.tenant_id
        authorize_tenant_resource(self.principal, tenant_id, ("professor:chat",))
        row = self.db.execute("""
          SELECT report_id,delegation_id,boss_id,state,progress_percent,summary,
                 evidence_refs_json,blockers_json,recommendations_json,
                 created_by_issuer,created_by_subject,created_at
          FROM tenant_department_reports WHERE tenant_id=? AND report_id=?
        """, (tenant_id, report_id)).fetchone()
        if row is None:
            raise LookupError("Department report was not found.")
        result = dict(row)
        for field, column in (
            ("evidence_refs", "evidence_refs_json"),
            ("blockers", "blockers_json"),
            ("recommendations", "recommendations_json"),
        ):
            result[field] = json.loads(result.pop(column))
        return result

    def list_recent(self, *, limit: int = 100) -> tuple[dict[str, Any], ...]:
        tenant_id = self.principal.tenant_id
        authorize_tenant_resource(self.principal, tenant_id, ("professor:chat",))
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200.")
        rows = self.db.execute("""
          SELECT report_id FROM tenant_department_reports
          WHERE tenant_id=?
          ORDER BY created_at DESC,report_id DESC LIMIT ?
        """, (tenant_id, limit)).fetchall()
        return tuple(self.get(row["report_id"]) for row in rows)

    def list_for_delegation(self, delegation_id: str, *, limit: int = 50) -> tuple[dict[str, Any], ...]:
        tenant_id = self.principal.tenant_id
        authorize_tenant_resource(self.principal, tenant_id, ("professor:chat",))
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200.")
        rows = self.db.execute("""
          SELECT report_id FROM tenant_department_reports
          WHERE tenant_id=? AND delegation_id=?
          ORDER BY created_at DESC,report_id LIMIT ?
        """, (tenant_id, delegation_id, limit)).fetchall()
        return tuple(self.get(row["report_id"]) for row in rows)
