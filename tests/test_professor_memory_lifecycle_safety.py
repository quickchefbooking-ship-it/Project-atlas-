"""Lifecycle safety tests for Professor's approved durable memory.

Approved memory must stop influencing future reasoning when it expires or is
explicitly superseded. These tests exercise the real repository and SQLite
schema, not a mocked retrieval function.
"""
import sqlite3
from datetime import datetime, timedelta, timezone

from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.tenant_professor_memory import (
    TenantProfessorMemoryRepository,
    initialize_tenant_memory_schema,
)


SCOPES = frozenset({"memory:propose", "memory:approve", "memory:read"})


def owner():
    return RequestPrincipal(
        "https://issuer.example.test", "owner-lifecycle", "tenant-lifecycle",
        True, SCOPES,
    )


def test_superseded_approved_lesson_is_excluded_from_future_retrieval(tmp_path):
    db = sqlite3.connect(tmp_path / "memory-supersession.sqlite")
    db.row_factory = sqlite3.Row
    initialize_tenant_memory_schema(db)
    repo = TenantProfessorMemoryRepository(db, owner())

    repo.propose(
        "lesson-old", category="operations", title="Old service threshold",
        content="For service planning use the old threshold of 60 units.",
    )
    repo.decide("lesson-old", decision="approved", rationale="Initially approved.")
    repo.propose(
        "lesson-new", category="operations", title="Updated service threshold",
        content="For service planning use the new threshold of 65 units.",
    )
    repo.decide("lesson-new", decision="approved", rationale="Replacement verified.")

    before = repo.retrieve("service planning threshold", limit=10)
    assert {item["proposal_id"] for item in before} == {"lesson-old", "lesson-new"}

    repo.confirm_supersession(
        "lesson-old", "lesson-new", confirmed=True,
        rationale="The newer verified standard replaces the obsolete threshold.",
    )
    after = repo.retrieve("service planning threshold", limit=10)
    assert [item["proposal_id"] for item in after] == ["lesson-new"]

    history = repo.list_supersessions()
    assert len(history) == 1
    assert history[0]["prior_proposal_id"] == "lesson-old"
    assert history[0]["replacement_proposal_id"] == "lesson-new"
    db.close()


def test_expired_approved_lesson_is_excluded_from_future_retrieval(tmp_path):
    db = sqlite3.connect(tmp_path / "memory-expiry.sqlite")
    db.row_factory = sqlite3.Row
    initialize_tenant_memory_schema(db)
    repo = TenantProfessorMemoryRepository(db, owner())
    repo.propose(
        "lesson-expired", category="operations", title="Expired checklist",
        content="A checklist for a routine service review.",
    )
    repo.decide("lesson-expired", decision="approved", rationale="Approved for testing.")

    expired_at = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    db.execute(
        """UPDATE tenant_professor_memory_proposals SET expires_at=?
           WHERE tenant_id=? AND proposal_id=?""",
        (expired_at, "tenant-lifecycle", "lesson-expired"),
    )
    db.commit()

    assert repo.retrieve("routine service review", limit=5) == ()
    db.close()


def test_supersession_requires_explicit_confirmation_and_two_approved_memories(tmp_path):
    db = sqlite3.connect(tmp_path / "memory-supersession-guards.sqlite")
    db.row_factory = sqlite3.Row
    initialize_tenant_memory_schema(db)
    repo = TenantProfessorMemoryRepository(db, owner())
    repo.propose(
        "lesson-approved", category="operations", title="Approved standard",
        content="Approved standard for routine checks.",
    )
    repo.decide("lesson-approved", decision="approved", rationale="Approved.")
    repo.propose(
        "lesson-pending", category="operations", title="Pending standard",
        content="Pending alternative for routine checks.",
    )

    try:
        repo.confirm_supersession(
            "lesson-approved", "lesson-pending", confirmed=True,
            rationale="Must reject pending replacement.",
        )
    except ValueError as exc:
        assert "approved" in str(exc)
    else:
        raise AssertionError("A pending replacement must not supersede approved memory.")

    try:
        repo.confirm_supersession(
            "lesson-approved", "lesson-approved", confirmed=True,
            rationale="Must reject self supersession.",
        )
    except ValueError as exc:
        assert "itself" in str(exc)
    else:
        raise AssertionError("A memory must not supersede itself.")

    try:
        repo.confirm_supersession(
            "lesson-approved", "lesson-approved", confirmed=False,
        )
    except ValueError as exc:
        assert "explicit owner confirmation" in str(exc)
    else:
        raise AssertionError("Supersession must require explicit confirmation.")
    db.close()
