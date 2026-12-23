"""Owner-scoped lesson candidates derived from evaluations; never auto-approved.

Candidates are suggestions for human review, not trusted memory, policy, prompts,
training data, or permissions. Promotion must use the separate memory approval API.
"""
from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone

from .identity_policy import RequestPrincipal, authorize_tenant_resource

MAX_LESSON_TEXT = 2_000
MAX_RATIONALE = 500


@dataclass(frozen=True)
class LessonCandidate:
    candidate_id: str
    source_evaluation_id: int
    title: str
    proposed_lesson: str
    rationale: str
    status: str
    created_at: str


def initialize_lesson_candidate_schema(db: sqlite3.Connection) -> None:
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS tenant_professor_lesson_candidates (
      candidate_id TEXT PRIMARY KEY,
      tenant_id TEXT NOT NULL,
      owner_key TEXT NOT NULL,
      source_evaluation_id INTEGER NOT NULL,
      title TEXT NOT NULL,
      proposed_lesson TEXT NOT NULL,
      rationale TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('pending','accepted_for_memory_review','rejected')),
      reviewer_key TEXT,
      reviewed_at TEXT,
      created_at TEXT NOT NULL,
      UNIQUE(tenant_id,owner_key,source_evaluation_id,candidate_id)
    );
    CREATE INDEX IF NOT EXISTS idx_professor_lesson_candidates_owner
      ON tenant_professor_lesson_candidates(tenant_id,owner_key,status,created_at DESC);
    CREATE TRIGGER IF NOT EXISTS professor_lesson_candidates_no_delete
      BEFORE DELETE ON tenant_professor_lesson_candidates BEGIN
      SELECT RAISE(ABORT,'lesson candidate history is append-only');
    END;
    """)


class TenantLessonCandidateRepository:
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

    @staticmethod
    def _text(value: str, label: str, maximum: int) -> str:
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
            raise ValueError(f"{label} must contain 1 to {maximum} characters.")
        return value.strip()

    def propose(self, *, candidate_id: str, source_evaluation_id: int,
                title: str, proposed_lesson: str, rationale: str) -> LessonCandidate:
        self._authorize("evaluations:write")
        candidate_id = self._text(candidate_id, "candidate_id", 128)
        title = self._text(title, "title", 120)
        proposed_lesson = self._text(proposed_lesson, "proposed_lesson", MAX_LESSON_TEXT)
        rationale = self._text(rationale, "rationale", MAX_RATIONALE)
        if isinstance(source_evaluation_id, bool) or not isinstance(source_evaluation_id, int) or source_evaluation_id < 1:
            raise ValueError("source_evaluation_id must be a positive integer.")
        now = datetime.now(timezone.utc).isoformat()
        with self.db:
            source = self.db.execute(
                """SELECT evaluation_id FROM tenant_professor_evaluations
                   WHERE evaluation_id=? AND tenant_id=? AND owner_key=?""",
                (source_evaluation_id, self.principal.tenant_id, self.owner_key),
            ).fetchone()
            if source is None:
                raise ValueError("Source evaluation was not found for this owner.")
            try:
                self.db.execute(
                    """INSERT INTO tenant_professor_lesson_candidates
                       (candidate_id,tenant_id,owner_key,source_evaluation_id,title,
                        proposed_lesson,rationale,status,created_at)
                       VALUES(?,?,?,?,?,?,?,'pending',?)""",
                    (candidate_id, self.principal.tenant_id, self.owner_key,
                     source_evaluation_id, title, proposed_lesson, rationale, now),
                )
            except sqlite3.IntegrityError:
                raise ValueError("Candidate ID already exists.") from None
        return LessonCandidate(candidate_id, source_evaluation_id, title,
                               proposed_lesson, rationale, "pending", now)

    def review(self, candidate_id: str, *, decision: str) -> None:
        self._authorize("memory:approve")
        candidate_id = self._text(candidate_id, "candidate_id", 128)
        if decision not in {"accepted_for_memory_review", "rejected"}:
            raise ValueError("Unsupported lesson review decision.")
        now = datetime.now(timezone.utc).isoformat()
        with self.db:
            row = self.db.execute(
                """SELECT status FROM tenant_professor_lesson_candidates
                   WHERE candidate_id=? AND tenant_id=? AND owner_key=?""",
                (candidate_id, self.principal.tenant_id, self.owner_key),
            ).fetchone()
            if row is None:
                raise ValueError("Lesson candidate not found.")
            if row["status"] != "pending":
                raise ValueError("Only pending lesson candidates can be reviewed.")
            self.db.execute(
                """UPDATE tenant_professor_lesson_candidates
                   SET status=?,reviewer_key=?,reviewed_at=?
                   WHERE candidate_id=? AND tenant_id=? AND owner_key=? AND status='pending'""",
                (decision, self.owner_key, now, candidate_id,
                 self.principal.tenant_id, self.owner_key),
            )

    def list(self, *, limit: int = 50) -> tuple[LessonCandidate, ...]:
        self._authorize("evaluations:read")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100.")
        rows = self.db.execute(
            """SELECT candidate_id,source_evaluation_id,title,proposed_lesson,
                      rationale,status,created_at
               FROM tenant_professor_lesson_candidates
               WHERE tenant_id=? AND owner_key=?
               ORDER BY created_at DESC LIMIT ?""",
            (self.principal.tenant_id, self.owner_key, limit),
        ).fetchall()
        return tuple(LessonCandidate(**dict(row)) for row in rows)
