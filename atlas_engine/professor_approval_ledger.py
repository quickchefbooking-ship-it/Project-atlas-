"""Append-only, single-use persistence for exact-action owner approvals.

This store records an approval reference and its later consumption as separate
immutable rows. It does not execute actions or grant general permissions.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from typing import Any

from .identity_policy import AuthorizationDenied, RequestPrincipal
from .professor_owner_approval import (
    OwnerApprovalError,
    OwnerApprovalReference,
    create_owner_approval_reference,
)


class ApprovalLedgerError(ValueError):
    """An approval-ledger operation is invalid."""


class ApprovalLedgerConflict(ApprovalLedgerError):
    """An approval was already registered or consumed."""


@dataclass(frozen=True)
class ConsumedApproval:
    reference: str
    action_id: str
    action_version: int
    target_ref: str
    target_version: str
    consumed_at: int


def initialize_owner_approval_ledger(db: sqlite3.Connection) -> None:
    """Create immutable approval and consumption tables."""
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS professor_owner_approvals (
      reference TEXT PRIMARY KEY,
      tenant_id TEXT NOT NULL,
      owner_key TEXT NOT NULL,
      action_id TEXT NOT NULL,
      action_version INTEGER NOT NULL CHECK(action_version > 0),
      parameters_json TEXT NOT NULL,
      target_ref TEXT NOT NULL,
      target_version TEXT NOT NULL,
      expires_at INTEGER NOT NULL,
      created_at INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS professor_owner_approval_consumptions (
      reference TEXT PRIMARY KEY REFERENCES professor_owner_approvals(reference),
      tenant_id TEXT NOT NULL,
      owner_key TEXT NOT NULL,
      consumed_at INTEGER NOT NULL
    );
    CREATE TRIGGER IF NOT EXISTS professor_owner_approvals_no_update
      BEFORE UPDATE ON professor_owner_approvals
      BEGIN SELECT RAISE(ABORT, 'Professor owner approvals are append-only'); END;
    CREATE TRIGGER IF NOT EXISTS professor_owner_approvals_no_delete
      BEFORE DELETE ON professor_owner_approvals
      BEGIN SELECT RAISE(ABORT, 'Professor owner approvals are append-only'); END;
    CREATE TRIGGER IF NOT EXISTS professor_owner_consumptions_no_update
      BEFORE UPDATE ON professor_owner_approval_consumptions
      BEGIN SELECT RAISE(ABORT, 'Professor approval consumptions are append-only'); END;
    CREATE TRIGGER IF NOT EXISTS professor_owner_consumptions_no_delete
      BEFORE DELETE ON professor_owner_approval_consumptions
      BEGIN SELECT RAISE(ABORT, 'Professor approval consumptions are append-only'); END;
    """)


class TenantOwnerApprovalLedger:
    """Tenant-bound immutable approval store with atomic one-time consumption."""

    def __init__(
        self,
        db: sqlite3.Connection,
        principal: RequestPrincipal,
        *,
        configured_owner_issuer: str,
        configured_owner_subject: str,
    ):
        if not isinstance(principal, RequestPrincipal):
            raise AuthorizationDenied("Verified owner identity required.")
        if (
            principal.issuer != configured_owner_issuer
            or principal.subject != configured_owner_subject
            or not principal.membership_active
            or "owner:approve" not in principal.scopes
        ):
            raise AuthorizationDenied("Only the configured active owner may use approval records.")
        self.db = db
        self.db.row_factory = sqlite3.Row
        self.principal = principal
        self.configured_owner_issuer = configured_owner_issuer
        self.configured_owner_subject = configured_owner_subject
        self.owner_key = hashlib.sha256(
            (principal.issuer + "\0" + principal.subject).encode("utf-8")
        ).hexdigest()

    def register(
        self,
        *,
        action_id: str,
        action_version: int,
        parameters: dict[str, Any],
        target_ref: str,
        target_version: str,
        expires_at: int,
        now: int,
    ) -> OwnerApprovalReference:
        """Create and append an exact-action owner approval record."""
        approval = create_owner_approval_reference(
            self.principal,
            configured_owner_issuer=self.configured_owner_issuer,
            configured_owner_subject=self.configured_owner_subject,
            action_id=action_id,
            action_version=action_version,
            parameters=parameters,
            target_ref=target_ref,
            target_version=target_version,
            expires_at=expires_at,
            now=now,
        )
        parameters_json = json.dumps(
            parameters, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False,
        )
        try:
            with self.db:
                self.db.execute(
                    """INSERT INTO professor_owner_approvals
                       (reference,tenant_id,owner_key,action_id,action_version,
                        parameters_json,target_ref,target_version,expires_at,created_at)
                       VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (approval.reference, self.principal.tenant_id, self.owner_key,
                     action_id, action_version, parameters_json, target_ref.strip(),
                     target_version.strip(), expires_at, now),
                )
        except sqlite3.IntegrityError:
            raise ApprovalLedgerConflict("Approval reference already exists.") from None
        return approval

    def consume(
        self,
        *,
        reference: str,
        action_id: str,
        action_version: int,
        parameters: dict[str, Any],
        target_ref: str,
        target_version: str,
        now: int,
    ) -> ConsumedApproval:
        """Atomically consume a still-valid approval for the exact bound action.

        A unique immutable consumption row prevents a second use, including
        concurrent attempts. Callers must still independently enforce their
        action-specific execution policy after this method succeeds.
        """
        if not isinstance(reference, str) or not reference.startswith("professor-owner-approval:v1:"):
            raise ApprovalLedgerError("A valid approval reference is required.")
        if type(now) is not int or now < 0:
            raise ApprovalLedgerError("Consumption time must be a non-negative integer.")
        if type(action_version) is not int or action_version < 1:
            raise ApprovalLedgerError("Action version must be a positive integer.")
        try:
            canonical = json.dumps(
                parameters, ensure_ascii=False, sort_keys=True,
                separators=(",", ":"), allow_nan=False,
            )
            if not isinstance(parameters, dict):
                raise ValueError
        except (TypeError, ValueError):
            raise ApprovalLedgerError("Exact action parameters must be JSON-safe.") from None

        try:
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                row = self.db.execute(
                    """SELECT * FROM professor_owner_approvals
                       WHERE reference=? AND tenant_id=? AND owner_key=?""",
                    (reference, self.principal.tenant_id, self.owner_key),
                ).fetchone()
                if row is None:
                    raise ApprovalLedgerError("Approval reference was not found.")
                if now >= row["expires_at"]:
                    raise ApprovalLedgerError("Approval reference has expired.")
                if (
                    action_id != row["action_id"]
                    or action_version != row["action_version"]
                    or canonical != row["parameters_json"]
                    or target_ref != row["target_ref"]
                    or target_version != row["target_version"]
                ):
                    raise ApprovalLedgerError("Requested action does not match the approved action.")
                expected = create_owner_approval_reference(
                    self.principal,
                    configured_owner_issuer=self.configured_owner_issuer,
                    configured_owner_subject=self.configured_owner_subject,
                    action_id=row["action_id"],
                    action_version=row["action_version"],
                    parameters=json.loads(row["parameters_json"]),
                    target_ref=row["target_ref"],
                    target_version=row["target_version"],
                    expires_at=row["expires_at"],
                    now=now,
                )
                if expected.reference != reference:
                    raise ApprovalLedgerError("Approval reference integrity check failed.")
                self.db.execute(
                    """INSERT INTO professor_owner_approval_consumptions
                       (reference,tenant_id,owner_key,consumed_at) VALUES(?,?,?,?)""",
                    (reference, self.principal.tenant_id, self.owner_key, now),
                )
        except sqlite3.IntegrityError:
            raise ApprovalLedgerConflict("Approval reference has already been consumed.") from None
        return ConsumedApproval(
            reference=reference,
            action_id=action_id,
            action_version=action_version,
            target_ref=target_ref,
            target_version=target_version,
            consumed_at=now,
        )
