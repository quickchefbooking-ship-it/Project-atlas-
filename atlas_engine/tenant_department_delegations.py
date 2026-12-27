"""Persistent, tenant-isolated proposal ledger for department delegations.

This stores reviewable instructions only. Rows are immutable proposals; this
module has no execution, model, plugin, or external-action integration.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import asdict
from typing import Any

from .department_leadership import DelegationOrder
from .identity_policy import RequestPrincipal, authorize_tenant_resource


class DelegationNotFound(LookupError):
    """A proposal does not exist in the caller's tenant."""


def initialize_department_delegation_schema(db: sqlite3.Connection) -> None:
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS tenant_department_delegations (
      tenant_id TEXT NOT NULL,
      delegation_id TEXT NOT NULL,
      boss_id TEXT NOT NULL,
      department_id TEXT NOT NULL,
      task TEXT NOT NULL,
      desired_outcome TEXT NOT NULL,
      priority TEXT NOT NULL CHECK(priority IN ('low','normal','high','urgent')),
      work_type TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status='proposed'),
      execution_authorized INTEGER NOT NULL DEFAULT 0 CHECK(execution_authorized=0),
      external_actions_authorized INTEGER NOT NULL DEFAULT 0 CHECK(external_actions_authorized=0),
      created_by_issuer TEXT NOT NULL,
      created_by_subject TEXT NOT NULL,
      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY(tenant_id,delegation_id)
    );
    CREATE INDEX IF NOT EXISTS idx_department_delegations_tenant_created
      ON tenant_department_delegations(tenant_id,created_at DESC,delegation_id);
    CREATE TRIGGER IF NOT EXISTS department_delegations_no_update
      BEFORE UPDATE ON tenant_department_delegations BEGIN
      SELECT RAISE(ABORT,'department delegation proposals are immutable');
    END;
    CREATE TRIGGER IF NOT EXISTS department_delegations_no_delete
      BEFORE DELETE ON tenant_department_delegations BEGIN
      SELECT RAISE(ABORT,'department delegation proposals are append-only');
    END;
    """)


class TenantDepartmentDelegationRepository:
    """Tenant-filtered append-only store for proposal-only delegation orders."""

    def __init__(self, db: sqlite3.Connection, principal: RequestPrincipal):
        if not isinstance(db, sqlite3.Connection):
            raise TypeError("A caller-owned SQLite connection is required.")
        if not isinstance(principal, RequestPrincipal):
            raise TypeError("A verified RequestPrincipal is required.")
        self.db = db
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.principal = principal
        initialize_department_delegation_schema(db)

    def _authorize(self, *scopes: str) -> str:
        authorize_tenant_resource(self.principal, self.principal.tenant_id, scopes)
        return self.principal.tenant_id

    def create(self, order: DelegationOrder) -> dict[str, Any]:
        tenant_id = self._authorize("professor:delegate")
        if not isinstance(order, DelegationOrder):
            raise TypeError("A validated DelegationOrder is required.")
        if order.tenant_id != tenant_id:
            raise ValueError("Delegation tenant does not match the verified principal.")
        if (order.status != "proposed" or order.execution_authorized
                or order.external_actions_authorized):
            raise ValueError("Only non-executable delegation proposals may be stored.")
        delegation_id = str(uuid.uuid4())
        with self.db:
            self.db.execute("""
              INSERT INTO tenant_department_delegations
                (tenant_id,delegation_id,boss_id,department_id,task,desired_outcome,
                 priority,work_type,status,execution_authorized,
                 external_actions_authorized,created_by_issuer,created_by_subject)
              VALUES(?,?,?,?,?,?,?,?, 'proposed',0,0,?,?)
            """, (
                tenant_id, delegation_id, order.boss_id, order.department_id,
                order.task, order.desired_outcome, order.priority, order.work_type,
                self.principal.issuer, self.principal.subject,
            ))
        return self.get(delegation_id)

    def get(self, delegation_id: str) -> dict[str, Any]:
        tenant_id = self._authorize("professor:chat")
        row = self.db.execute("""
          SELECT delegation_id,boss_id,department_id,task,desired_outcome,priority,
                 work_type,status,execution_authorized,external_actions_authorized,
                 created_by_issuer,created_by_subject,created_at
          FROM tenant_department_delegations
          WHERE tenant_id=? AND delegation_id=?
        """, (tenant_id, delegation_id)).fetchone()
        if row is None:
            raise DelegationNotFound("Delegation proposal was not found.")
        result = dict(row)
        result["execution_authorized"] = bool(result["execution_authorized"])
        result["external_actions_authorized"] = bool(result["external_actions_authorized"])
        return result

    def list(self, *, limit: int = 50) -> tuple[dict[str, Any], ...]:
        tenant_id = self._authorize("professor:chat")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200.")
        rows = self.db.execute("""
          SELECT delegation_id,boss_id,department_id,task,desired_outcome,priority,
                 work_type,status,execution_authorized,external_actions_authorized,
                 created_by_issuer,created_by_subject,created_at
          FROM tenant_department_delegations
          WHERE tenant_id=? ORDER BY created_at DESC,delegation_id LIMIT ?
        """, (tenant_id, limit)).fetchall()
        return tuple(self._normalize(row) for row in rows)

    @staticmethod
    def _normalize(row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        result["execution_authorized"] = bool(result["execution_authorized"])
        result["external_actions_authorized"] = bool(result["external_actions_authorized"])
        return result
