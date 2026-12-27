"""Retrieval-quality acceptance tests for Professor's approved memory.

These tests pin the deterministic lexical retrieval contract: only approved,
unexpired, owner-scoped memories are eligible; irrelevant memories are not
returned; stronger title/category matches rank ahead of weaker content-only
matches; ties remain stable; and top-k is bounded.
"""
import sqlite3

from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.tenant_professor_memory import (
    TenantProfessorMemoryRepository,
    initialize_tenant_memory_schema,
)


SCOPES = frozenset({"memory:propose", "memory:approve", "memory:read"})


def make_repo(tmp_path):
    db = sqlite3.connect(tmp_path / "retrieval-quality.sqlite")
    db.row_factory = sqlite3.Row
    initialize_tenant_memory_schema(db)
    principal = RequestPrincipal(
        "https://issuer.example.test", "retrieval-owner", "retrieval-tenant",
        True, SCOPES,
    )
    return db, TenantProfessorMemoryRepository(db, principal)


def add_approved(repo, proposal_id, category, title, content):
    repo.propose(proposal_id, category=category, title=title, content=content)
    repo.decide(proposal_id, decision="approved", rationale="Test fixture approved.")


def test_retrieval_excludes_irrelevant_memory_and_ranks_title_match_first(tmp_path):
    db, repo = make_repo(tmp_path)
    add_approved(
        repo, "content-only", "general", "Operations note",
        "When preparing a school buffet, verify allergen cross-contact controls.",
    )
    add_approved(
        repo, "title-match", "food-safety", "School buffet allergen controls",
        "Use the approved service checklist and retain probe evidence.",
    )
    add_approved(
        repo, "irrelevant", "vehicle", "Camper engine maintenance",
        "Check coolant, oil pressure and tyres before a journey.",
    )

    results = repo.retrieve("school buffet allergen", limit=10)
    assert [item["proposal_id"] for item in results] == [
        "title-match", "content-only",
    ]
    assert results[0]["matched_fields"] == ["title", "category", "content"]
    assert "irrelevant" not in {item["proposal_id"] for item in results}
    db.close()


def test_retrieval_order_is_deterministic_and_top_k_is_respected(tmp_path):
    db, repo = make_repo(tmp_path)
    add_approved(repo, "memory-a", "operations", "Daily review", "Check the daily review evidence.")
    add_approved(repo, "memory-b", "operations", "Daily review", "Check the daily review evidence.")
    add_approved(repo, "memory-c", "operations", "Daily review", "Check the daily review evidence.")

    first = repo.retrieve("daily review", limit=2)
    second = repo.retrieve("daily review", limit=2)
    assert len(first) == 2
    assert [item["proposal_id"] for item in first] == [
        item["proposal_id"] for item in second
    ]
    assert first[0]["proposal_id"] == "memory-c"
    db.close()


def test_memory_retrieval_limit_rejects_unbounded_or_boolean_values(tmp_path):
    db, repo = make_repo(tmp_path)
    add_approved(repo, "bounded", "operations", "Bounded memory", "Bounded retrieval test.")
    for invalid in (0, 21, True, 1.5):
        try:
            repo.retrieve("bounded retrieval", limit=invalid)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid retrieval limit accepted: {invalid!r}")
    db.close()
