import sqlite3

from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.tenant_professor_memory import (
    TenantProfessorMemoryRepository,
    initialize_tenant_memory_schema,
)


MEMORY_SCOPES = frozenset({
    "memory:propose",
    "memory:approve",
    "memory:read",
    "memory:delete",
})


def principal(subject="alice", tenant="tenant-a"):
    return RequestPrincipal(
        "https://issuer.example.test", subject, tenant, True, MEMORY_SCOPES
    )


def repository(db, subject="alice", tenant="tenant-a"):
    return TenantProfessorMemoryRepository(db, principal(subject, tenant))


def test_real_repository_retrieval_excludes_pending_and_rejected_memories():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    initialize_tenant_memory_schema(db)
    memory = repository(db)

    memory.propose("approved-1", category="format", title="Preferred response format",
                   content="Use concise numbered steps.")
    memory.decide("approved-1", decision="approved", rationale="Owner confirmed.")
    memory.propose("pending-1", category="format", title="Pending response format",
                   content="Use an unapproved secret phrase.")
    memory.propose("rejected-1", category="format", title="Rejected response format",
                   content="Use a rejected instruction.")
    memory.decide("rejected-1", decision="rejected", rationale="Not accurate.")

    found = memory.retrieve("response format concise numbered steps secret phrase rejected instruction")
    ids = {item["proposal_id"] for item in found}
    assert "approved-1" in ids
    assert "pending-1" not in ids
    assert "rejected-1" not in ids
    db.close()


def test_real_repository_retrieval_excludes_superseded_approved_memory():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    initialize_tenant_memory_schema(db)
    memory = repository(db)

    for proposal_id, title, content in (
        ("old", "Trading risk rule", "Use old risk threshold."),
        ("new", "Trading risk rule", "Use updated risk threshold."),
    ):
        memory.propose(proposal_id, category="trading", title=title, content=content)
        memory.decide(proposal_id, decision="approved", rationale="Reviewed.")
    memory.confirm_supersession("old", "new", confirmed=True, rationale="Updated policy.")

    found = memory.retrieve("trading risk rule threshold")
    ids = {item["proposal_id"] for item in found}
    assert "new" in ids
    assert "old" not in ids
    db.close()


def test_real_repository_retrieval_isolated_by_owner_and_tenant():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    initialize_tenant_memory_schema(db)
    alice = repository(db)
    bob = repository(db, subject="bob")
    other_tenant = repository(db, subject="alice", tenant="tenant-b")

    alice.propose("alice-private", category="project", title="Private project preference",
                  content="Alice private retrieval phrase.")
    alice.decide("alice-private", decision="approved", rationale="Owner approved.")
    bob.propose("bob-private", category="project", title="Private project preference",
                content="Bob private retrieval phrase.")
    bob.decide("bob-private", decision="approved", rationale="Owner approved.")
    other_tenant.propose("tenant-private", category="project", title="Private project preference",
                         content="Tenant B private retrieval phrase.")
    other_tenant.decide("tenant-private", decision="approved", rationale="Owner approved.")

    alice_ids = {item["proposal_id"] for item in alice.retrieve("private project preference retrieval phrase")}
    assert alice_ids == {"alice-private"}
    db.close()


def test_real_repository_retrieval_requires_memory_read_scope():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    initialize_tenant_memory_schema(db)
    no_read = RequestPrincipal(
        "https://issuer.example.test", "alice", "tenant-a", True,
        frozenset({"memory:propose", "memory:approve"}),
    )
    memory = TenantProfessorMemoryRepository(db, no_read)
    try:
        memory.retrieve("anything relevant")
    except Exception as exc:
        assert exc.__class__.__name__ == "AuthorizationDenied"
    else:
        raise AssertionError("Retrieval without memory:read must be denied.")
    db.close()
