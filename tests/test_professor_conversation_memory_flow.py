"""End-to-end API checks that approved durable memory reaches reasoning context."""
import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas_engine.conversation_contract import ConversationOutput
from atlas_engine.conversation_service import ConversationService
from atlas_engine.http_identity import require_verified_principal
from atlas_engine.identity_policy import RequestPrincipal
from atlas_engine.professor_conversation_api import router
from atlas_engine.tenant_conversation_repository import initialize_tenant_conversation_schema
from atlas_engine.tenant_professor_memory import TenantProfessorMemoryRepository, initialize_tenant_memory_schema
from atlas_engine.tenant_professor_requests import initialize_professor_request_schema
from atlas_engine.tenant_reasoning_audit import initialize_reasoning_audit_schema


SCOPES = frozenset({
    "conversations:read", "conversations:write", "conversations:delete",
    "professor:chat", "memory:propose", "memory:approve", "memory:read",
})


class CapturingProvider:
    name = "memory-flow-test"

    def __init__(self):
        self.calls = []

    def respond(self, conversation):
        self.calls.append(conversation)
        last = conversation.messages[-1].content
        if "decomposition now" in last.lower():
            answer = '{"steps":[{"step_id":"answer","objective":"Answer the user"}]}'
        else:
            answer = "I have considered the available context."
        return ConversationOutput(text=answer, provider=self.name, model="fixture-v1")


def make_app(tmp_path):
    path = tmp_path / "professor-memory-flow.sqlite"
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    initialize_tenant_conversation_schema(db)
    initialize_reasoning_audit_schema(db)
    initialize_tenant_memory_schema(db)
    initialize_professor_request_schema(db)
    principal = RequestPrincipal(
        "https://issuer.example.test", "alice", "tenant-a", True, SCOPES
    )
    memory = TenantProfessorMemoryRepository(db, principal)
    memory.propose(
        "approved-learning-lesson",
        category="workflow",
        title="Verified learning lesson",
        content="When asked for a checkpoint, give a concise ordered execution plan and distinguish verified work from proposals.",
    )
    memory.decide(
        "approved-learning-lesson",
        decision="approved",
        rationale="Explicit owner approval in isolated test fixture.",
    )
    memory.propose(
        "pending-learning-lesson",
        category="workflow",
        title="Pending unapproved lesson",
        content="PENDING_CANARY_MUST_NEVER_ENTER_REASONING_CONTEXT",
    )
    db.close()

    app = FastAPI()
    app.state.tenant_data_path = str(path)
    provider = CapturingProvider()
    app.state.test_provider = provider
    app.state.conversation_service = ConversationService(provider)
    app.dependency_overrides[require_verified_principal] = lambda: principal
    app.include_router(router)
    return TestClient(app), provider


def test_approved_memory_reaches_actual_conversation_reasoning_context(tmp_path):
    client, provider = make_app(tmp_path)
    response = client.post(
        "/professor/conversation",
        json={"message": "Please give me a checkpoint execution plan."},
    )
    assert response.status_code == 200
    assert response.json()["execution_enabled"] is False

    # The pipeline makes a planning call and an answer call. Approved memory is
    # supplied as reference context to both; it must not become an instruction.
    assert len(provider.calls) >= 2
    prompt_text = "\n".join(
        message.content for call in provider.calls for message in call.messages
    )
    assert "Verified learning lesson" in prompt_text
    assert "PENDING_CANARY_MUST_NEVER_ENTER_REASONING_CONTEXT" not in prompt_text


def test_memory_read_scope_absence_does_not_inject_durable_memory(tmp_path):
    client, provider = make_app(tmp_path)
    no_memory_read = RequestPrincipal(
        "https://issuer.example.test", "alice", "tenant-a", True,
        frozenset({"conversations:read", "conversations:write",
                   "conversations:delete", "professor:chat"}),
    )
    client.app.dependency_overrides[require_verified_principal] = lambda: no_memory_read
    response = client.post(
        "/professor/conversation",
        json={"message": "Please give me a checkpoint execution plan."},
    )
    assert response.status_code == 200
    prompt_text = "\n".join(
        message.content for call in provider.calls for message in call.messages
    )
    assert "Verified learning lesson" not in prompt_text
