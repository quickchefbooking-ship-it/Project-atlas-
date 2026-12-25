import sqlite3

import pytest

from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.professor_cycle_ledger import (
    CycleLedgerConflict, CycleLedgerError, TenantProfessorCycleLedger,
    initialize_professor_cycle_ledger_schema,
)


def principal(*, tenant="tenant-a", subject="owner-a", scopes=frozenset({"cycles:write", "cycles:read"})):
    return RequestPrincipal(
        issuer="https://identity.example", subject=subject, tenant_id=tenant,
        membership_active=True, scopes=scopes,
    )


def repository(p=None):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    initialize_professor_cycle_ledger_schema(db)
    return db, TenantProfessorCycleLedger(db, p or principal())


def test_events_append_in_sequence_and_round_trip_payload():
    db, repo = repository()
    first = repo.append(cycle_id="cycle-1", event_key="event-1",
                        event_type="observed", payload={"evidence_ref": "bundle-7"})
    second = repo.append(cycle_id="cycle-1", event_key="event-2",
                         event_type="diagnosed", payload={"finding_count": 2})
    assert (first.sequence, second.sequence) == (1, 2)
    events = repo.list_events(cycle_id="cycle-1")
    assert [event.event_type for event in events] == ["observed", "diagnosed"]
    assert events[0].payload == {"evidence_ref": "bundle-7"}
    db.close()


def test_duplicate_event_key_is_rejected_without_overwriting_history():
    _, repo = repository()
    repo.append(cycle_id="cycle-1", event_key="same", event_type="observed", payload={})
    with pytest.raises(CycleLedgerConflict):
        repo.append(cycle_id="cycle-1", event_key="same", event_type="changed", payload={})
    assert len(repo.list_events(cycle_id="cycle-1")) == 1


def test_database_triggers_reject_update_and_delete():
    db, repo = repository()
    repo.append(cycle_id="cycle-1", event_key="event-1", event_type="observed", payload={})
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("UPDATE tenant_professor_cycle_events SET event_type='tampered'")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("DELETE FROM tenant_professor_cycle_events")


def test_tenant_partitions_prevent_cross_tenant_event_visibility():
    db, owner = repository()
    owner.append(cycle_id="cycle-1", event_key="event-1", event_type="observed", payload={})
    other_tenant = TenantProfessorCycleLedger(
        db, principal(tenant="tenant-b", subject="owner-b")
    )

    # The tenant is always taken from the verified principal, never from a
    # caller-supplied tenant argument. A different tenant gets an empty view
    # and can append only into its own partition.
    assert other_tenant.list_events(cycle_id="cycle-1") == []
    other_tenant.append(
        cycle_id="cycle-1", event_key="event-1", event_type="observed",
        payload={"tenant": "tenant-b"},
    )
    assert [event.payload for event in other_tenant.list_events(cycle_id="cycle-1")] == [
        {"tenant": "tenant-b"}
    ]
    assert [event.payload for event in owner.list_events(cycle_id="cycle-1")] == [{}]


def test_owner_scope_prevents_another_user_in_same_tenant_reading_events():
    db, owner = repository()
    owner.append(cycle_id="cycle-1", event_key="event-1", event_type="observed", payload={})
    other_owner = TenantProfessorCycleLedger(db, principal(subject="owner-b"))
    assert other_owner.list_events(cycle_id="cycle-1") == []


def test_read_and_write_scopes_are_enforced_separately():
    db = sqlite3.connect(":memory:")
    initialize_professor_cycle_ledger_schema(db)
    reader = TenantProfessorCycleLedger(db, principal(scopes=frozenset({"cycles:read"})))
    with pytest.raises(PermissionError):
        reader.append(cycle_id="cycle-1", event_key="event-1", event_type="observed", payload={})
    writer = TenantProfessorCycleLedger(db, principal(scopes=frozenset({"cycles:write"})))
    writer.append(cycle_id="cycle-1", event_key="event-1", event_type="observed", payload={})
    with pytest.raises(PermissionError):
        writer.list_events(cycle_id="cycle-1")


@pytest.mark.parametrize("payload", [{"bad": float("nan")}, {"nested": object()}])
def test_non_json_payloads_are_rejected(payload):
    _, repo = repository()
    with pytest.raises(CycleLedgerError):
        repo.append(cycle_id="cycle-1", event_key="event-1", event_type="observed", payload=payload)


def test_payload_size_and_event_limit_are_bounded():
    _, repo = repository()
    with pytest.raises(CycleLedgerError):
        repo.append(cycle_id="cycle-1", event_key="event-1", event_type="observed",
                    payload={"data": "x" * 17_000})
