from fastapi.testclient import TestClient

import app as app_module


def test_private_routes_fail_closed_when_api_key_is_not_configured(monkeypatch):
    monkeypatch.setattr(app_module, "API_REQUIRE_AUTH", True)
    monkeypatch.setattr(app_module, "API_KEY", None)
    monkeypatch.delenv("ATLAS_API_KEY", raising=False)

    response = TestClient(app_module.app).get("/tasks")

    assert response.status_code == 503
    assert TestClient(app_module.app).get("/health").status_code == 200


def test_private_routes_require_the_configured_api_key(monkeypatch):
    monkeypatch.setattr(app_module, "API_REQUIRE_AUTH", True)
    monkeypatch.setattr(app_module, "API_KEY", "test-secret")
    monkeypatch.delenv("ATLAS_API_KEY", raising=False)
    client = TestClient(app_module.app)

    assert client.get("/tasks").status_code == 401
    response = client.get("/tasks", headers={"X-API-Key": "test-secret"})

    assert response.status_code == 200


def test_every_private_api_route_declares_the_api_key_dependency():
    from fastapi.routing import APIRoute

    intentionally_public = {
        ("/health", "GET"),
        ("/build-info", "GET"),
        ("/media/health", "GET"),
        ("/professor/sources", "GET"),
        ("/professor/learning", "GET"),
        ("/professor/voice", "GET"),
        ("/professor/chat", "GET"),
        ("/professor/command", "GET"),
        ("/identity/login-readiness", "GET"),
        ("/identity/login", "GET"),
        ("/identity/callback", "GET"),
        ("/launch/readiness", "GET"),
        ("/professor/evidence-review", "GET"),
        ("/professor/report", "GET"),
    }
    verified_identity_routes = {
        ("/identity/me", "GET"),
        ("/identity/logout", "POST"),
        ("/professor/tenant/plans/{plan_id}", "GET"),
        ("/professor/tenant/plans", "POST"),
        ("/professor/tenant/plans/{plan_id}/prepare", "POST"),
        ("/professor/tenant/plans/{plan_id}/execute-next", "POST"),
        ("/professor/tenant/plans/{plan_id}/cancel", "POST"),
        ("/professor/tenant/plans/{plan_id}/evidence/{bundle_step_id}/review", "POST"),
        ("/professor/tenant/plans/{plan_id}/evidence/{bundle_step_id}/review", "GET"),
        ("/professor/tenant/plans/{plan_id}/ask", "POST"),
        ("/professor/tenant/plans/{plan_id}/preview", "GET"),
        ("/professor/tenant/evaluations", "POST"),
        ("/professor/tenant/evaluations", "GET"),
        ("/professor/tenant/evaluations/summary", "GET"),
        ("/professor/tenant/lessons", "POST"),
        ("/professor/tenant/lessons", "GET"),
        ("/professor/tenant/lessons/{candidate_id}/decision", "POST"),
        ("/professor/tenant/lessons/{candidate_id}/memory-proposal", "POST"),
        ("/professor/tenant/plans/{plan_id}/ask", "POST"),
        ("/professor/tenant/sources", "POST"),
        ("/professor/tenant/sources/{document_id}/review", "POST"),
        ("/professor/tenant/sources/{document_id}/assessments", "POST"),
        ("/professor/tenant/sources/{document_id}/assessments", "GET"),
        ("/professor/conversation", "POST"),
        ("/professor/tenant/plans/suggest", "POST"),
        ("/professor/conversations", "GET"),
        ("/professor/conversations/{conversation_id}", "GET"),
        ("/professor/conversations/{conversation_id}", "DELETE"),
        ("/professor/conversations/{conversation_id}/audit", "GET"),
        ("/professor/conversations/{conversation_id}/trace", "GET"),
        ("/professor/conversations/{conversation_id}/audit/verify", "GET"),
        ("/professor/memory/proposals", "POST"),
        ("/professor/memory/proposals", "GET"),
        ("/professor/memory/proposals/{proposal_id}/decision", "POST"),
        ("/professor/memory/retrieve", "POST"),
        ("/professor/memory/{proposal_id}", "DELETE"),
        ("/professor/memory/cleanup", "POST"),
        ("/professor/memory/proposals/{prior_proposal_id}/supersession", "POST"),
        ("/professor/memory/supersessions", "GET"),
    }
    unprotected = []
    for route in app_module.app.routes:
        if not isinstance(route, APIRoute):
            continue
        for method in route.methods or set():
            if (route.path, method) in intentionally_public:
                continue
            if (route.path, method) in verified_identity_routes:
                protected = any(
                    dependency.call is app_module.require_verified_principal
                    for dependency in route.dependant.dependencies
                )
            else:
                protected = any(
                    dependency.call is app_module.require_api_key
                    for dependency in route.dependant.dependencies
                )
            if not protected:
                unprotected.append(f"{method} {route.path}")

    assert unprotected == []


def test_task_creation_rejects_unbounded_intake_payloads(monkeypatch, tmp_path):
    from atlas_engine import storage

    monkeypatch.setattr(storage, "DB_PATH", str(tmp_path / "bounded-task-intake.db"))
    storage.init_db()
    monkeypatch.setattr(app_module, "API_REQUIRE_AUTH", True)
    monkeypatch.setattr(app_module, "API_KEY", "test-secret")
    monkeypatch.delenv("ATLAS_API_KEY", raising=False)
    client = TestClient(app_module.app)
    headers = {"X-API-Key": "test-secret"}

    valid = {
        "title": "Bounded task",
        "description": "A normal task description.",
        "success_criteria": [{"field": "value", "operator": "==", "expected_value": 1}],
    }
    oversized_payloads = [
        {**valid, "title": "t" * 201},
        {**valid, "description": "d" * 10_001},
        {**valid, "success_criteria": [{"field": "value", "operator": "==", "expected_value": i} for i in range(101)]},
        {**valid, "success_criteria": {"field": "value", "operator": "==", "expected_value": "x" * 16_385}},
    ]

    for payload in oversized_payloads:
        response = client.post("/tasks", json=payload, headers=headers)
        assert response.status_code == 422

    assert storage.list_tasks(limit=10) == []


def test_task_creation_rejects_non_finite_success_criteria(monkeypatch, tmp_path):
    from atlas_engine import storage

    monkeypatch.setattr(storage, "DB_PATH", str(tmp_path / "finite-task-criteria.db"))
    storage.init_db()
    monkeypatch.setattr(app_module, "API_REQUIRE_AUTH", True)
    monkeypatch.setattr(app_module, "API_KEY", "test-secret")
    monkeypatch.delenv("ATLAS_API_KEY", raising=False)
    client = TestClient(app_module.app)

    response = client.post(
        "/tasks",
        headers={"X-API-Key": "test-secret"},
        content='{"title":"Finite task","description":"Reject NaN criteria","success_criteria":{"field":"value","operator":"==","expected_value":NaN}}',
    )

    assert response.status_code == 422
    error_detail = response.json()["detail"][0]
    assert error_detail["type"] in {"task_criteria_invalid", "model_attributes_type"}
    assert "input" not in error_detail
    assert "ctx" not in error_detail
    assert storage.list_tasks(limit=10) == []


def test_development_entrypoint_binds_loopback_when_authentication_is_disabled(monkeypatch):
    import uvicorn

    captured = {}
    monkeypatch.setattr(app_module, "API_REQUIRE_AUTH", False)
    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: captured.update(kwargs))

    app_module.run_server()

    assert captured["host"] == "127.0.0.1"
    assert captured["port"] == 8000
    assert captured["reload"] is False


def test_development_entrypoint_binds_loopback_when_authentication_is_enabled(monkeypatch):
    import uvicorn

    captured = {}
    monkeypatch.setattr(app_module, "API_REQUIRE_AUTH", True)
    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: captured.update(kwargs))

    app_module.run_server()

    assert captured["host"] == "127.0.0.1"
    assert captured["port"] == 8000
    assert captured["reload"] is False


def test_proposal_review_is_disabled_even_with_shared_api_key_until_verified_identity_exists(monkeypatch):
    monkeypatch.setattr(app_module, "API_REQUIRE_AUTH", True)
    monkeypatch.setattr(app_module, "API_KEY", "test-secret")
    monkeypatch.delenv("ATLAS_API_KEY", raising=False)
    client = TestClient(app_module.app)

    response = client.post(
        "/proposals/proposal-example/review",
        headers={"X-API-Key": "test-secret"},
        json={"action": "approve", "approved_by": "forged-admin"},
    )

    assert response.status_code == 503
    assert "verified human identity" in response.json()["detail"]



def test_identity_introspection_does_not_accept_shared_api_key_as_human_identity(monkeypatch):
    monkeypatch.setattr(app_module, "API_REQUIRE_AUTH", True)
    monkeypatch.setattr(app_module, "API_KEY", "test-secret")
    monkeypatch.delenv("ATLAS_API_KEY", raising=False)

    response = TestClient(app_module.app).get("/identity/me", headers={"X-API-Key": "test-secret"})

    assert response.status_code == 503
    assert "Verified user identity is not configured" in response.json()["detail"]

def test_launch_readiness_is_non_secret_and_never_claims_live_provider_verification(monkeypatch):
    monkeypatch.delenv("ATLAS_OIDC_CLIENT_ID", raising=False)
    monkeypatch.delenv("ATLAS_OIDC_REDIRECT_URI", raising=False)
    app_module.app.state.identity_service = None
    app_module.app.state.tenant_data_path = None
    app_module.app.state.conversation_service = app_module.ConversationService()

    response = TestClient(app_module.app).get("/launch/readiness")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "not_ready"
    assert payload["checks"]["verified_api_identity"] is False
    assert payload["checks"]["hosted_browser_login_configuration"] is False
    assert payload["checks"]["tenant_data_storage"] is False
    assert payload["checks"]["reasoning_provider_configured"] is False
    assert payload["checks"]["live_provider_round_trip_verified"] is False
    assert payload["execution_enabled"] is False
    assert "ATLAS_OIDC_CLIENT_ID" not in response.text
    assert "api_key" not in response.text.lower()


def test_task_input_model_rejects_non_finite_success_criteria_directly():
    import pytest
    from pydantic import ValidationError
    from atlas_engine.task_manager import TaskInput

    with pytest.raises(ValidationError) as error:
        TaskInput.model_validate({
            "title": "Finite task",
            "description": "Reject NaN criteria",
            "success_criteria": {
                "field": "value",
                "operator": "==",
                "expected_value": float("nan"),
            },
        })

    assert error.value.errors()[0]["type"] == "task_criteria_invalid"
