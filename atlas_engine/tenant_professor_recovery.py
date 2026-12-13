"""Append-only, tenant/owner-scoped operator decisions for Professor request recovery.

This ledger records explicit human decisions about ambiguous requests. It never
retries provider work and never treats a timeout as proof of non-completion.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from typing import Literal

from .identity_policy import AuthorizationDenied, RequestPrincipal, authorize_tenant_resource

_DECISIONS = frozenset({"outcome_unknown", "abandoned"})
_KEY_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_REASON_MIN = 20
_REASON_MAX = 2000
_ZERO_HASH = "0" * 64


class RecoveryRequestNotFound(LookupError):
    """The request is not visible in the verified tenant/owner scope."""


class RecoveryDecisionConflict(ValueError):
    """The requested recovery decision conflicts with the current request state."""


class RecoveryLedgerIntegrityError(RuntimeError):
    """Stored recovery events do not form a valid, verifiable hash chain."""


@dataclass(frozen=True)
class RecoveryEvent:
    event_id: int
    idempotency_key: str
    decision: str
    reason: str
    operator_issuer: str
    operator_subject: str
    created_at: str
    previous_hash: str
    event_hash: str


def initialize_professor_recovery_schema(db: sqlite3.Connection) -> None:
    """Create a separate append-only decision ledger; safe to call at startup."""
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("""
    CREATE TABLE IF NOT EXISTS tenant_professor_recovery_events (
      event_id INTEGER PRIMARY KEY AUTOINCREMENT,
      tenant_id TEXT NOT NULL,
      owner_key TEXT NOT NULL,
      idempotency_key TEXT NOT NULL,
      decision TEXT NOT NULL CHECK(decision IN ('outcome_unknown','abandoned')),
      reason TEXT NOT NULL CHECK(length(reason) BETWEEN 20 AND 2000),
      operator_issuer TEXT NOT NULL,
      operator_subject TEXT NOT NULL,
      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      previous_hash TEXT NOT NULL CHECK(length(previous_hash)=64),
      event_hash TEXT NOT NULL UNIQUE CHECK(length(event_hash)=64),
      FOREIGN KEY(tenant_id,owner_key,idempotency_key)
        REFERENCES tenant_professor_requests(tenant_id,owner_key,idempotency_key)
    )
    """)
    db.execute("""
    CREATE INDEX IF NOT EXISTS idx_professor_recovery_request
      ON tenant_professor_recovery_events(tenant_id,owner_key,idempotency_key,event_id)
    """)
    db.execute("""
    CREATE UNIQUE INDEX IF NOT EXISTS uq_professor_recovery_single_decision
      ON tenant_professor_recovery_events(tenant_id,owner_key,idempotency_key)
    """)
    db.execute("""
    CREATE TRIGGER IF NOT EXISTS professor_recovery_no_update
    BEFORE UPDATE ON tenant_professor_recovery_events
    BEGIN SELECT RAISE(ABORT, 'recovery events are append-only'); END
    """)
    db.execute("""
    CREATE TRIGGER IF NOT EXISTS professor_recovery_no_delete
    BEFORE DELETE ON tenant_professor_recovery_events
    BEGIN SELECT RAISE(ABORT, 'recovery events are append-only'); END
    """)


class TenantProfessorRecoveryRepository:
    def __init__(self, db: sqlite3.Connection, principal: RequestPrincipal):
        if not isinstance(principal, RequestPrincipal):
            raise TypeError("A verified RequestPrincipal is required.")
        self.db = db
        self.principal = principal
        self.owner_key = hashlib.sha256(
            (principal.issuer + "\0" + principal.subject).encode("utf-8")
        ).hexdigest()

    def _authorize(self) -> None:
        authorize_tenant_resource(
            self.principal, self.principal.tenant_id,
            {"professor:requests:reconcile"},
        )

    def _visible_request(self, key: str):
        row = self.db.execute(
            """SELECT request_sha256,status FROM tenant_professor_requests
               WHERE tenant_id=? AND owner_key=? AND idempotency_key=?""",
            (self.principal.tenant_id, self.owner_key, key),
        ).fetchone()
        if row is None:
            raise RecoveryRequestNotFound("Request not found.")
        return row

    @staticmethod
    def _event_hash(payload: dict) -> str:
        encoded = json.dumps(
            payload, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False,
        )
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()

    def _verify_event_chain(self, *, key: str, request_hash: str, events: list) -> None:
        previous_hash = _ZERO_HASH
        for row in events:
            payload = {
                "tenant_id": self.principal.tenant_id,
                "owner_key": self.owner_key,
                "idempotency_key": key,
                "request_sha256": request_hash,
                "decision": row["decision"],
                "reason": row["reason"],
                "operator_issuer": row["operator_issuer"],
                "operator_subject": row["operator_subject"],
                "previous_hash": previous_hash,
            }
            expected_hash = self._event_hash(payload)
            if row["previous_hash"] != previous_hash or row["event_hash"] != expected_hash:
                raise RecoveryLedgerIntegrityError("Professor recovery ledger integrity check failed.")
            previous_hash = row["event_hash"]

    def inspect(self, *, key: str) -> dict:
        self._authorize()
        if not isinstance(key, str) or not _KEY_PATTERN.fullmatch(key):
            raise ValueError("Invalid idempotency key.")
        request = self._visible_request(key)
        events = self.db.execute(
            """SELECT event_id,decision,reason,operator_issuer,operator_subject,
                      created_at,previous_hash,event_hash
               FROM tenant_professor_recovery_events
               WHERE tenant_id=? AND owner_key=? AND idempotency_key=?
               ORDER BY event_id""",
            (self.principal.tenant_id, self.owner_key, key),
        ).fetchall()
        self._verify_event_chain(
            key=key, request_hash=request["request_sha256"], events=events,
        )
        return {
            "ledger_integrity": "verified",
            "idempotency_key": key,
            "request_hash": request["request_sha256"],
            "request_status": request["status"],
            "events": [dict(row) for row in events],
        }

    def decide(
        self, *, key: str, decision: Literal["outcome_unknown", "abandoned"],
        reason: str,
    ) -> RecoveryEvent:
        self._authorize()
        if not isinstance(key, str) or not _KEY_PATTERN.fullmatch(key):
            raise ValueError("Invalid idempotency key.")
        if not isinstance(decision, str) or decision not in _DECISIONS:
            raise ValueError("Unsupported recovery decision.")
        if not isinstance(reason, str) or not (_REASON_MIN <= len(reason.strip()) <= _REASON_MAX):
            raise ValueError("A reason of 20 to 2000 characters is required.")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            request = self._visible_request(key)
            if request["status"] != "pending":
                raise RecoveryDecisionConflict("Only pending requests can be reconciled.")
            existing = self.db.execute(
                """SELECT event_id FROM tenant_professor_recovery_events
                   WHERE tenant_id=? AND owner_key=? AND idempotency_key=? LIMIT 1""",
                (self.principal.tenant_id, self.owner_key, key),
            ).fetchone()
            if existing is not None:
                raise RecoveryDecisionConflict("A recovery decision has already been recorded.")
            previous_hash = _ZERO_HASH
            event_payload = {
                "tenant_id": self.principal.tenant_id,
                "owner_key": self.owner_key,
                "idempotency_key": key,
                "request_sha256": request["request_sha256"],
                "decision": decision,
                "reason": reason.strip(),
                "operator_issuer": self.principal.issuer,
                "operator_subject": self.principal.subject,
                "previous_hash": previous_hash,
            }
            event_hash = self._event_hash(event_payload)
            cursor = self.db.execute(
                """INSERT INTO tenant_professor_recovery_events
                   (tenant_id,owner_key,idempotency_key,decision,reason,
                    operator_issuer,operator_subject,previous_hash,event_hash)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (self.principal.tenant_id, self.owner_key, key, decision,
                 reason.strip(), self.principal.issuer, self.principal.subject,
                 previous_hash, event_hash),
            )
            row = self.db.execute(
                """SELECT event_id,created_at FROM tenant_professor_recovery_events
                   WHERE event_id=?""", (cursor.lastrowid,),
            ).fetchone()
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return RecoveryEvent(
            event_id=row["event_id"], idempotency_key=key,
            decision=decision, reason=reason.strip(),
            operator_issuer=self.principal.issuer,
            operator_subject=self.principal.subject,
            created_at=row["created_at"], previous_hash=previous_hash,
            event_hash=event_hash,
        )
