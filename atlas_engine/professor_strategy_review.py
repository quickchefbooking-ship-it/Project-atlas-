"""Tenant-scoped, append-only storage and independent review for Professor strategies.

A strategy candidate is research output, not executable trading authority. The
repository stores a canonical immutable snapshot and derives review state from a
separate append-only decision record. Schema creation is always explicit.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import sqlite3
import uuid
from typing import Any

from .identity_policy import RequestPrincipal, authorize_tenant_resource
from .professor_strategy_workshop import (
    ProfessorStrategyCandidate,
    StrategyResearchRequest,
)
from .tenant_professor_memory import TenantProfessorMemoryRepository

MAX_CANDIDATE_BYTES = 16_384
MAX_RATIONALE_CHARS = 1_000
MAX_LIST_LIMIT = 100


class StrategyCandidateNotFound(LookupError):
    """Candidate is not visible in the verified principal's tenant."""


class StrategyReviewConflict(RuntimeError):
    """A candidate already has a final review decision."""


@dataclass(frozen=True)
class StrategyCandidateRecord:
    candidate_id: str
    tenant_id: str
    owner_key: str
    candidate: dict[str, Any]
    content_sha256: str
    status: str
    created_at: str
    reviewer_key: str | None = None
    reviewer_issuer: str | None = None
    reviewer_subject: str | None = None
    decision: str | None = None
    rationale: str | None = None
    decided_at: str | None = None
    runtime_promotion: str = "disabled"


@dataclass(frozen=True)
class StrategyDecisionRecord:
    candidate_id: str
    decision: str
    reviewer_key: str
    reviewer_issuer: str
    reviewer_subject: str
    rationale: str
    created_at: str


def _owner_key(principal: RequestPrincipal) -> str:
    return hashlib.sha256(
        (principal.issuer + "\0" + principal.subject).encode("utf-8")
    ).hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def initialize_tenant_strategy_review_schema(db: sqlite3.Connection) -> None:
    """Explicitly create isolated strategy review tables; never called at startup."""
    if not isinstance(db, sqlite3.Connection):
        raise TypeError("A caller-owned SQLite connection is required.")
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS tenant_professor_strategy_candidates (
          candidate_id TEXT NOT NULL,
          tenant_id TEXT NOT NULL,
          owner_key TEXT NOT NULL,
          proposer_issuer TEXT NOT NULL,
          proposer_subject TEXT NOT NULL,
          candidate_version TEXT NOT NULL,
          candidate_json TEXT NOT NULL,
          content_sha256 TEXT NOT NULL CHECK(length(content_sha256)=64),
          created_at TEXT NOT NULL,
          PRIMARY KEY(tenant_id,owner_key,candidate_id),
          UNIQUE(candidate_id)
        );
        CREATE TABLE IF NOT EXISTS tenant_professor_strategy_decisions (
          decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
          candidate_id TEXT NOT NULL UNIQUE,
          tenant_id TEXT NOT NULL,
          owner_key TEXT NOT NULL,
          reviewer_key TEXT NOT NULL,
          reviewer_issuer TEXT NOT NULL,
          reviewer_subject TEXT NOT NULL,
          decision TEXT NOT NULL CHECK(decision IN ('approved','rejected')),
          rationale TEXT NOT NULL,
          created_at TEXT NOT NULL,
          FOREIGN KEY(tenant_id,owner_key,candidate_id)
            REFERENCES tenant_professor_strategy_candidates(tenant_id,owner_key,candidate_id)
            ON DELETE RESTRICT
        );
        CREATE INDEX IF NOT EXISTS idx_professor_strategy_candidates_owner
          ON tenant_professor_strategy_candidates(tenant_id,owner_key,created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_professor_strategy_candidates_review
          ON tenant_professor_strategy_candidates(tenant_id,created_at DESC);
        CREATE TRIGGER IF NOT EXISTS professor_strategy_candidates_no_update
          BEFORE UPDATE ON tenant_professor_strategy_candidates BEGIN
          SELECT RAISE(ABORT,'strategy candidate snapshots are immutable');
        END;
        CREATE TRIGGER IF NOT EXISTS professor_strategy_candidates_no_delete
          BEFORE DELETE ON tenant_professor_strategy_candidates BEGIN
          SELECT RAISE(ABORT,'strategy candidate snapshots are immutable');
        END;
        CREATE TRIGGER IF NOT EXISTS professor_strategy_decisions_no_update
          BEFORE UPDATE ON tenant_professor_strategy_decisions BEGIN
          SELECT RAISE(ABORT,'strategy decisions are append-only');
        END;
        CREATE TRIGGER IF NOT EXISTS professor_strategy_decisions_no_delete
          BEFORE DELETE ON tenant_professor_strategy_decisions BEGIN
          SELECT RAISE(ABORT,'strategy decisions are append-only');
        END;
        """
    )


class TenantStrategyReviewRepository:
    """Persist Professor candidates and reviewer decisions for one verified principal."""

    def __init__(self, db: sqlite3.Connection, principal: RequestPrincipal):
        if not isinstance(db, sqlite3.Connection):
            raise TypeError("A caller-owned SQLite connection is required.")
        if not isinstance(principal, RequestPrincipal):
            raise TypeError("A verified RequestPrincipal is required.")
        self.db = db
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.principal = principal
        self.owner_key = _owner_key(principal)

    def _authorize(self, scope: str) -> None:
        authorize_tenant_resource(self.principal, self.principal.tenant_id, {scope})

    @staticmethod
    def _decode(row: sqlite3.Row) -> StrategyCandidateRecord:
        candidate = json.loads(row["candidate_json"])
        canonical = json.dumps(
            candidate, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
        )
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if digest != row["content_sha256"]:
            raise ValueError("Stored strategy candidate digest does not match immutable provenance.")
        return StrategyCandidateRecord(
            candidate_id=row["candidate_id"],
            tenant_id=row["tenant_id"],
            owner_key=row["owner_key"],
            candidate=candidate,
            content_sha256=row["content_sha256"],
            status=row["decision"] or "pending_review",
            created_at=row["created_at"],
            reviewer_key=row["reviewer_key"],
            reviewer_issuer=row["reviewer_issuer"],
            reviewer_subject=row["reviewer_subject"],
            decision=row["decision"],
            rationale=row["rationale"],
            decided_at=row["decided_at"],
        )

    def propose(self, candidate: ProfessorStrategyCandidate) -> StrategyCandidateRecord:
        """Store only a validated, pending and non-executable Professor candidate."""
        self._authorize("strategies:propose")
        if not isinstance(candidate, ProfessorStrategyCandidate):
            raise TypeError("A ProfessorStrategyCandidate is required.")
        record = candidate.to_record()
        if (
            record.get("reasoning_status") != "ready"
            or record.get("approval_status") != "pending_review"
            or record.get("execution_enabled") is not False
        ):
            raise ValueError("Only ready, pending and non-executable Professor candidates may be stored.")
        if (
            not isinstance(record.get("candidate_version"), str)
            or not record["candidate_version"].strip()
            or not isinstance(record.get("professor_provider"), str)
            or not record["professor_provider"].strip()
            or not isinstance(record.get("professor_model"), str)
            or not record["professor_model"].strip()
        ):
            raise ValueError("Professor candidate provenance is incomplete.")

        encoded = json.dumps(
            record, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
        )
        encoded_bytes = encoded.encode("utf-8")
        if len(encoded_bytes) > MAX_CANDIDATE_BYTES:
            raise ValueError("Strategy candidate exceeds the storage limit.")
        digest = hashlib.sha256(encoded_bytes).hexdigest()
        candidate_id = uuid.uuid4().hex
        created_at = _utc_now()
        with self.db:
            self.db.execute(
                """INSERT INTO tenant_professor_strategy_candidates
                   (candidate_id,tenant_id,owner_key,proposer_issuer,proposer_subject,
                    candidate_version,candidate_json,content_sha256,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    candidate_id, self.principal.tenant_id, self.owner_key,
                    self.principal.issuer, self.principal.subject,
                    record["candidate_version"], encoded, digest, created_at,
                ),
            )
        return StrategyCandidateRecord(
            candidate_id=candidate_id,
            tenant_id=self.principal.tenant_id,
            owner_key=self.owner_key,
            candidate=json.loads(encoded),
            content_sha256=digest,
            status="pending_review",
            created_at=created_at,
        )

    def list_owned(self, *, limit: int = 50) -> tuple[StrategyCandidateRecord, ...]:
        self._authorize("strategies:read")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_LIST_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_LIST_LIMIT}.")
        rows = self.db.execute(
            """SELECT c.*,d.decision,d.reviewer_key,d.reviewer_issuer,d.reviewer_subject,
                      d.rationale,d.created_at AS decided_at
               FROM tenant_professor_strategy_candidates c
               LEFT JOIN tenant_professor_strategy_decisions d
                 ON d.candidate_id=c.candidate_id AND d.tenant_id=c.tenant_id
               WHERE c.tenant_id=? AND c.owner_key=?
               ORDER BY c.created_at DESC,c.candidate_id LIMIT ?""",
            (self.principal.tenant_id, self.owner_key, limit),
        ).fetchall()
        return tuple(self._decode(row) for row in rows)

    def list_pending_for_review(self, *, limit: int = 50) -> tuple[StrategyCandidateRecord, ...]:
        self._authorize("strategies:review")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_LIST_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_LIST_LIMIT}.")
        rows = self.db.execute(
            """SELECT c.*,NULL AS decision,NULL AS reviewer_key,NULL AS reviewer_issuer,
                      NULL AS reviewer_subject,NULL AS rationale,NULL AS decided_at
               FROM tenant_professor_strategy_candidates c
               WHERE c.tenant_id=?
                 AND NOT EXISTS (
                   SELECT 1 FROM tenant_professor_strategy_decisions d
                   WHERE d.candidate_id=c.candidate_id AND d.tenant_id=c.tenant_id
                 )
               ORDER BY c.created_at,c.candidate_id LIMIT ?""",
            (self.principal.tenant_id, limit),
        ).fetchall()
        return tuple(self._decode(row) for row in rows)

    def get_for_review(self, candidate_id: str) -> StrategyCandidateRecord:
        self._authorize("strategies:review")
        if not isinstance(candidate_id, str) or not candidate_id.strip():
            raise ValueError("candidate_id is required.")
        row = self.db.execute(
            """SELECT c.*,d.decision,d.reviewer_key,d.reviewer_issuer,d.reviewer_subject,
                      d.rationale,d.created_at AS decided_at
               FROM tenant_professor_strategy_candidates c
               LEFT JOIN tenant_professor_strategy_decisions d
                 ON d.candidate_id=c.candidate_id AND d.tenant_id=c.tenant_id
               WHERE c.candidate_id=? AND c.tenant_id=?""",
            (candidate_id.strip(), self.principal.tenant_id),
        ).fetchone()
        if row is None:
            raise StrategyCandidateNotFound("Strategy candidate was not found.")
        return self._decode(row)

    def review(
        self, candidate_id: str, *, decision: str, rationale: str
    ) -> StrategyDecisionRecord:
        self._authorize("strategies:review")
        if not isinstance(candidate_id, str) or not candidate_id.strip():
            raise ValueError("candidate_id is required.")
        if decision not in {"approved", "rejected"}:
            raise ValueError("decision must be approved or rejected.")
        if not isinstance(rationale, str) or not rationale.strip() or len(rationale.strip()) > MAX_RATIONALE_CHARS:
            raise ValueError(f"rationale must contain 1-{MAX_RATIONALE_CHARS} characters.")
        created_at = _utc_now()
        try:
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                row = self.db.execute(
                    """SELECT owner_key,proposer_issuer,proposer_subject
                       FROM tenant_professor_strategy_candidates
                       WHERE candidate_id=? AND tenant_id=?""",
                    (candidate_id.strip(), self.principal.tenant_id),
                ).fetchone()
                if row is None:
                    raise StrategyCandidateNotFound("Strategy candidate was not found.")
                if (
                    row["proposer_issuer"] == self.principal.issuer
                    and row["proposer_subject"] == self.principal.subject
                ):
                    raise PermissionError("Independent review is required; a different reviewer must decide this strategy candidate.")
                self.db.execute(
                    """INSERT INTO tenant_professor_strategy_decisions
                       (candidate_id,tenant_id,owner_key,reviewer_key,reviewer_issuer,
                        reviewer_subject,decision,rationale,created_at)
                       VALUES(?,?,?,?,?,?,?,?,?)""",
                    (
                        candidate_id.strip(), self.principal.tenant_id, row["owner_key"],
                        self.owner_key, self.principal.issuer, self.principal.subject,
                        decision, rationale.strip(), created_at,
                    ),
                )
        except sqlite3.IntegrityError:
            raise StrategyReviewConflict("This strategy candidate already has a final review decision.") from None
        return StrategyDecisionRecord(
            candidate_id=candidate_id.strip(),
            decision=decision,
            reviewer_key=self.owner_key,
            reviewer_issuer=self.principal.issuer,
            reviewer_subject=self.principal.subject,
            rationale=rationale.strip(),
            created_at=created_at,
        )

    def get_approved_owned(self, candidate_id: str) -> StrategyCandidateRecord:
        """Return an independently approved candidate without activating or promoting it."""
        self._authorize("strategies:read")
        if not isinstance(candidate_id, str) or not candidate_id.strip():
            raise ValueError("candidate_id is required.")
        row = self.db.execute(
            """SELECT c.*,d.decision,d.reviewer_key,d.reviewer_issuer,d.reviewer_subject,
                      d.rationale,d.created_at AS decided_at
               FROM tenant_professor_strategy_candidates c
               JOIN tenant_professor_strategy_decisions d
                 ON d.candidate_id=c.candidate_id AND d.tenant_id=c.tenant_id
               WHERE c.candidate_id=? AND c.tenant_id=? AND c.owner_key=? AND d.decision='approved'""",
            (candidate_id.strip(), self.principal.tenant_id, self.owner_key),
        ).fetchone()
        if row is None:
            raise StrategyCandidateNotFound("Approved strategy candidate was not found.")
        if row["reviewer_key"] == self.owner_key:
            raise PermissionError("Only an independent review can approve a strategy candidate.")
        return self._decode(row)


class ProfessorStrategyResearchService:
    """Generate through Professor first, then persist the resulting pending candidate."""

    def __init__(
        self,
        workshop: Any,
        repository: TenantStrategyReviewRepository,
        *,
        memory_repository: TenantProfessorMemoryRepository | None = None,
    ):
        if not callable(getattr(workshop, "propose", None)):
            raise TypeError("A Professor strategy workshop is required.")
        if not isinstance(repository, TenantStrategyReviewRepository):
            raise TypeError("A tenant strategy review repository is required.")
        if memory_repository is not None:
            if not isinstance(memory_repository, TenantProfessorMemoryRepository):
                raise TypeError("A tenant Professor memory repository is required.")
            strategy_principal = repository.principal
            memory_principal = memory_repository.principal
            if (
                strategy_principal.issuer != memory_principal.issuer
                or strategy_principal.subject != memory_principal.subject
                or strategy_principal.tenant_id != memory_principal.tenant_id
            ):
                raise ValueError("Strategy and memory repositories must use the same verified tenant and owner.")
        self.workshop = workshop
        self.repository = repository
        self.memory_repository = memory_repository

    def propose(self, request: StrategyResearchRequest) -> StrategyCandidateRecord:
        if not isinstance(request, StrategyResearchRequest):
            raise TypeError("A validated StrategyResearchRequest is required.")
        approved_memory = ()
        if self.memory_repository is not None:
            query = " ".join((
                request.objective,
                *request.market_scope,
                *request.timeframes,
                "adaptive strategy research",
            ))
            # retrieve() returns only approved, unexpired, non-superseded memory
            # owned by the same verified tenant/principal and requires memory:read.
            approved_memory = tuple(self.memory_repository.retrieve(query, limit=5))
        candidate = self.workshop.propose(request, approved_memory=approved_memory)
        return self.repository.propose(candidate)
