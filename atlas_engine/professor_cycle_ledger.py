"""Tenant-scoped append-only event ledger for Professor improvement cycles."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from typing import Any

from .identity_policy import RequestPrincipal, authorize_tenant_resource


_KEY = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_MAX_PAYLOAD = 16_384
_MAX_EVENTS = 500


class CycleLedgerError(ValueError):
    """An improvement-cycle ledger operation is invalid."""


class CycleLedgerConflict(CycleLedgerError):
    """A cycle or event identifier has already been used or changed."""


@dataclass(frozen=True)
class CycleEvent:
    tenant_id: str
    cycle_id: str
    sequence: int
    event_key: str
    event_type: str
    payload: dict[str, Any]
    actor_key: str
    created_at: str


def initialize_professor_cycle_ledger_schema(db: sqlite3.Connection) -> None:
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS tenant_professor_cycle_events (
      event_id INTEGER PRIMARY KEY AUTOINCREMENT,
      tenant_id TEXT NOT NULL,
      owner_key TEXT NOT NULL,
      cycle_id TEXT NOT NULL,
      sequence INTEGER NOT NULL CHECK(sequence > 0),
      event_key TEXT NOT NULL,
      event_type TEXT NOT NULL,
      payload_json TEXT NOT NULL,
      actor_key TEXT NOT NULL,
      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      UNIQUE(tenant_id, owner_key, cycle_id, sequence),
      UNIQUE(tenant_id, owner_key, cycle_id, event_key)
    );
    CREATE INDEX IF NOT EXISTS idx_professor_cycle_events_owner
      ON tenant_professor_cycle_events(tenant_id, owner_key, cycle_id, sequence);
    CREATE TRIGGER IF NOT EXISTS professor_cycle_events_no_update
      BEFORE UPDATE ON tenant_professor_cycle_events
      BEGIN SELECT RAISE(ABORT, 'Professor cycle events are append-only'); END;
    CREATE TRIGGER IF NOT EXISTS professor_cycle_events_no_delete
      BEFORE DELETE ON tenant_professor_cycle_events
      BEGIN SELECT RAISE(ABORT, 'Professor cycle events are append-only'); END;
    """)


class TenantProfessorCycleLedger:
    """Append-only event store; callers must pass verified server-side identity."""

    def __init__(self, db: sqlite3.Connection, principal: RequestPrincipal):
        if not isinstance(principal, RequestPrincipal):
            raise TypeError("A verified RequestPrincipal is required.")
        self.db = db
        self.db.row_factory = sqlite3.Row
        self.principal = principal
        self.owner_key = hashlib.sha256(
            (principal.issuer + "\0" + principal.subject).encode("utf-8")
        ).hexdigest()

    def _authorize(self, scope: str) -> None:
        authorize_tenant_resource(self.principal, self.principal.tenant_id, {scope})

    def append(
        self, *, cycle_id: str, event_key: str, event_type: str,
        payload: dict[str, Any], expected_sequence: int | None = None,
    ) -> CycleEvent:
        self._authorize("cycles:write")
        for value, label in ((cycle_id, "cycle_id"), (event_key, "event_key"), (event_type, "event_type")):
            if not isinstance(value, str) or not _KEY.fullmatch(value):
                raise CycleLedgerError(f"{label} must be 1-128 safe characters.")
        if expected_sequence is not None and (type(expected_sequence) is not int or expected_sequence < 0):
            raise CycleLedgerError("expected_sequence must be a non-negative integer.")
        if not isinstance(payload, dict):
            raise CycleLedgerError("payload must be a JSON object.")
        try:
            encoded = json.dumps(
                payload, ensure_ascii=False, sort_keys=True,
                separators=(",", ":"), allow_nan=False,
            )
        except (TypeError, ValueError):
            raise CycleLedgerError("payload must contain JSON-safe values.") from None
        if len(encoded.encode("utf-8")) > _MAX_PAYLOAD:
            raise CycleLedgerError("payload exceeds the 16 KiB limit.")

        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            existing = self.db.execute(
                """SELECT event_id FROM tenant_professor_cycle_events
                   WHERE tenant_id=? AND owner_key=? AND cycle_id=? AND event_key=?""",
                (self.principal.tenant_id, self.owner_key, cycle_id, event_key),
            ).fetchone()
            if existing:
                raise CycleLedgerConflict("event_key has already been used for this cycle.")
            count = self.db.execute(
                """SELECT COUNT(*) AS total FROM tenant_professor_cycle_events
                   WHERE tenant_id=? AND owner_key=? AND cycle_id=?""",
                (self.principal.tenant_id, self.owner_key, cycle_id),
            ).fetchone()["total"]
            if expected_sequence is not None and count != expected_sequence:
                raise CycleLedgerConflict("Cycle history changed; reload before applying this transition.")
            if count >= _MAX_EVENTS:
                raise CycleLedgerError("Cycle event limit reached.")
            sequence = count + 1
            cursor = self.db.execute(
                """INSERT INTO tenant_professor_cycle_events
                   (tenant_id,owner_key,cycle_id,sequence,event_key,event_type,payload_json,actor_key)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (self.principal.tenant_id, self.owner_key, cycle_id, sequence,
                 event_key, event_type, encoded, self.owner_key),
            )
            row = self.db.execute(
                "SELECT * FROM tenant_professor_cycle_events WHERE event_id=?",
                (cursor.lastrowid,),
            ).fetchone()
        return self._to_event(row)

    def list_events(self, *, cycle_id: str, limit: int = 100) -> list[CycleEvent]:
        self._authorize("cycles:read")
        if not isinstance(cycle_id, str) or not _KEY.fullmatch(cycle_id):
            raise CycleLedgerError("cycle_id must be 1-128 safe characters.")
        if type(limit) is not int or not 1 <= limit <= 500:
            raise CycleLedgerError("limit must be between 1 and 500.")
        rows = self.db.execute(
            """SELECT * FROM tenant_professor_cycle_events
               WHERE tenant_id=? AND owner_key=? AND cycle_id=?
               ORDER BY sequence ASC LIMIT ?""",
            (self.principal.tenant_id, self.owner_key, cycle_id, limit),
        ).fetchall()
        return [self._to_event(row) for row in rows]

    @staticmethod
    def _to_event(row: sqlite3.Row) -> CycleEvent:
        return CycleEvent(
            tenant_id=row["tenant_id"], cycle_id=row["cycle_id"],
            sequence=row["sequence"], event_key=row["event_key"],
            event_type=row["event_type"], payload=json.loads(row["payload_json"]),
            actor_key=row["actor_key"], created_at=row["created_at"],
        )
