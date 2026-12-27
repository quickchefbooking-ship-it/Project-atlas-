"""Acceptance tests for tenant/owner isolation of Professor's durable memory."""
import sqlite3

from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.tenant_professor_memory import (
    TenantProfessorMemoryRepository,
    initialize_tenant_memory_schema,
)


SCOPES = frozenset({"memory:propose", "memory:approve", "memory:read"})


def principal(tenant, subject):
    return RequestPrincipal(
        "https://issuer.example.test", subject, tenant, True, SCOPES
    )


def test_approved_memory_is_visible_only_to_its_owner_and_tenant(tmp_path):
    db_path = tmp_path / "professor-memory-isolation.sqlite"
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    initialize_tenant_memory_schema(db)

    owner_a = principal("tenant-a", "owner-a")
    same_tenant_other_owner = principal("tenant-a", "owner-b")
    other_tenant_owner = principal("tenant-b", "owner-c")

    owner_memory = TenantProfessorMemoryRepository(db, owner_a)
    owner_memory.propose(
        "private-learning-lesson",
        category="lesson",
        title="Private approved lesson",
        content="A private owner lesson about evidence-based task review.",
    )
    owner_memory.decide(
        "private-learning-lesson",
        decision="approved",
        rationale="Owner-approved for this account only.",
    )

    assert len(owner_memory.retrieve("evidence-based task review")) == 1
    assert TenantProfessorMemoryRepository(
        db, same_tenant_other_owner
    ).retrieve("evidence-based task review") == ()
    assert TenantProfessorMemoryRepository(
        db, other_tenant_owner
    ).retrieve("evidence-based task review") == ()
    db.close()
