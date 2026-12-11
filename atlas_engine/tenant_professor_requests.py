"""Durable, tenant-scoped idempotency for Professor conversation requests.

A request is reserved before provider work. Pending requests are never
re-executed automatically: an ambiguous timeout must be reconciled explicitly.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass

from .identity_policy import RequestPrincipal, authorize_tenant_resource

_KEY_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


class IdempotencyConflict(ValueError):
    """The key was already used for a different canonical request."""


class IdempotencyInProgress(RuntimeError):
    """The same request is durably reserved but has no terminal result."""


@dataclass(frozen=True)
class RequestReservation:
    request_hash: str
    status: str
    response_json: str | None
    created: bool


def initialize_professor_request_schema(db: sqlite3.Connection) -> None:
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("""
    CREATE TABLE IF NOT EXISTS tenant_professor_requests (
      tenant_id TEXT NOT NULL,
      owner_key TEXT NOT NULL,
      idempotency_key TEXT NOT NULL,
      request_sha256 TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('pending','completed')),
      response_json TEXT,
      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY(tenant_id,owner_key,idempotency_key),
      CHECK((status='pending' AND response_json IS NULL) OR
            (status='completed' AND response_json IS NOT NULL))
    )
    """)
    db.execute("""
    CREATE INDEX IF NOT EXISTS idx_professor_requests_pending
      ON tenant_professor_requests(status,updated_at)
    """)


class TenantProfessorRequestRepository:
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
            self.principal, self.principal.tenant_id, {"conversations:write"}
        )

    @staticmethod
    def canonical_hash(*, message: str, conversation_id: str | None) -> str:
        canonical = json.dumps(
            {"message": message, "conversation_id": conversation_id},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def reserve(self, *, key: str, request_hash: str) -> RequestReservation:
        self._authorize()
        if not isinstance(key, str) or not _KEY_PATTERN.fullmatch(key):
            raise ValueError("Idempotency key must be 1 to 128 safe characters.")
        if not isinstance(request_hash, str) or len(request_hash) != 64:
            raise ValueError("Invalid canonical request hash.")
        with self.db:
            inserted = self.db.execute(
                """INSERT INTO tenant_professor_requests
                   (tenant_id,owner_key,idempotency_key,request_sha256,status)
                   VALUES(?,?,?,?, 'pending')
                   ON CONFLICT(tenant_id,owner_key,idempotency_key) DO NOTHING""",
                (self.principal.tenant_id, self.owner_key, key, request_hash),
            )
            row = self.db.execute(
                """SELECT request_sha256,status,response_json
                   FROM tenant_professor_requests
                   WHERE tenant_id=? AND owner_key=? AND idempotency_key=?""",
                (self.principal.tenant_id, self.owner_key, key),
            ).fetchone()
        if row["request_sha256"] != request_hash:
            raise IdempotencyConflict("Idempotency key was already used for a different request.")
        return RequestReservation(row["request_sha256"], row["status"], row["response_json"], inserted.rowcount == 1)

    def complete(self, *, key: str, request_hash: str, response: dict, manage_transaction: bool = True) -> None:
        self._authorize()
        encoded = json.dumps(
            response, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        )
        statement = """UPDATE tenant_professor_requests
           SET status='completed',response_json=?,updated_at=CURRENT_TIMESTAMP
           WHERE tenant_id=? AND owner_key=? AND idempotency_key=?
             AND request_sha256=? AND status='pending'"""
        args = (encoded, self.principal.tenant_id, self.owner_key, key, request_hash)
        if manage_transaction:
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                cursor = self.db.execute(statement, args)
        else:
            cursor = self.db.execute(statement, args)
        if cursor.rowcount != 1:
            raise IdempotencyInProgress("Request reservation is no longer pending.")


    def redact_conversation_responses(
        self, *, conversation_id: str, manage_transaction: bool = True
    ) -> int:
        """Erase replayable answer bodies while retaining minimal idempotency tombstones."""
        self._authorize()
        query = """SELECT idempotency_key,response_json
                   FROM tenant_professor_requests
                   WHERE tenant_id=? AND owner_key=? AND status='completed'
                     AND response_json IS NOT NULL"""
        args = (self.principal.tenant_id, self.owner_key)

        def redact() -> int:
            rows = self.db.execute(query, args).fetchall()
            changed = 0
            for row in rows:
                try:
                    response = json.loads(row["response_json"])
                except (TypeError, json.JSONDecodeError):
                    continue
                if response.get("conversation_id") != conversation_id:
                    continue
                cursor = self.db.execute(
                    """UPDATE tenant_professor_requests
                       SET response_json=?,updated_at=CURRENT_TIMESTAMP
                       WHERE tenant_id=? AND owner_key=? AND idempotency_key=?
                         AND status='completed'""",
                    (
                        json.dumps({"_redacted": True}, separators=(",", ":")),
                        self.principal.tenant_id, self.owner_key, row["idempotency_key"],
                    ),
                )
                changed += cursor.rowcount
            return changed

        if manage_transaction:
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                return redact()
        return redact()
