import os

import pytest
from fastapi.testclient import TestClient

from atlas_project_ai.agent import AgentStreamEvent
from atlas_project_ai.api.main import _configure_langsmith_destination, app, service
from atlas_project_ai.api.schemas import (
    AgentApprovalRequest,
    AgentDecision,
    AgentGraphEvent,
    AgentResponse,
)

AUTH_HEADERS = {"Authorization": "Bearer test-atlas-token"}


@pytest.fixture(autouse=True)
def configured_bearer_token(monkeypatch):
    monkeypatch.setenv("ATLAS_AUTH_TOKEN", "test-atlas-token")


def test_health_endpoint():
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_agent_destination_removes_legacy_project_variables(monkeypatch):
    monkeypatch.setenv("LANGSMITH_AGENT_ID", "atlas-project-ai")
    monkeypatch.setenv("LANGSMITH_AGENT_ENVIRONMENT", "local")
    monkeypatch.setenv("LANGCHAIN_PROJECT", "atlas-copilot")
    monkeypatch.setenv("LANGCHAIN_SESSION", "stale-session")
    monkeypatch.setenv("LANGSMITH_PROJECT", "stale-project")

    _configure_langsmith_destination()

    assert "LANGCHAIN_PROJECT" not in os.environ
    assert "LANGCHAIN_SESSION" not in os.environ
    assert "LANGSMITH_PROJECT" not in os.environ


def test_vite_fallback_port_is_allowed_by_cors():
    with TestClient(app) as client:
        response = client.options(
            "/summarize",
            headers={
                "Origin": "http://localhost:5175",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == (
        "http://localhost:5175"
    )


def test_documents_contract_and_pagination():
    with TestClient(app, headers=AUTH_HEADERS) as client:
        response = client.get("/documents?limit=5&offset=0")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 0
    assert body["limit"] == 5
    assert isinstance(body["documents"], list)


def test_documents_reject_invalid_limit():
    with TestClient(app, headers=AUTH_HEADERS) as client:
        response = client.get("/documents?limit=500")
    assert response.status_code == 422


def test_ingest_without_refresh_requires_previous_result():
    service.last_result = None
    service.last_ingest_at = None

    with TestClient(app, headers=AUTH_HEADERS) as client:
        response = client.post("/ingest", json={"refresh": False})

    assert response.status_code == 409


def test_summarize_explains_missing_llm_configuration(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)

    with TestClient(app, headers=AUTH_HEADERS) as client:
        response = client.post(
            "/summarize",
            json={"text": "A valid ticket description for summarization."},
        )

    assert response.status_code == 503
    assert "LLM_API_KEY" in response.json()["detail"]
    assert "uv run dev" in response.json()["detail"]


def test_chat_stream_emits_tokens_and_completion():
    class FakeSummarizer:
        async def stream_answer(self, text):
            assert text == "A valid ticket description for streaming."
            yield "A streamed "
            yield "answer for agent@example.com"

    with TestClient(app, headers=AUTH_HEADERS) as client:
        app.state.summarizer = FakeSummarizer()
        response = client.post(
            "/chat/stream",
            json={"text": "A valid ticket description for streaming."},
        )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert (
        'event: token\ndata: "A streamed answer for [REDACTED_EMAIL]"'
        in response.text
    )
    assert "agent@example.com" not in response.text
    assert 'event: done\ndata: ""' in response.text


def test_agent_stream_emits_trace_and_completion(monkeypatch, tmp_path):
    class FakeAgent:
        async def stream(
            self,
            question,
            *,
            allowed_record_ids,
            thread_id,
            resume_from_checkpoint,
            resume_from_interrupt,
            approval,
        ):
            assert question == "A valid ticket description for agent."
            assert allowed_record_ids is None
            assert thread_id is None
            assert resume_from_checkpoint is False
            assert resume_from_interrupt is False
            assert approval is None
            yield AgentStreamEvent(
                "trace",
                AgentDecision(
                    step=1,
                    thought="Search the knowledge base.",
                    action="knowledge_search",
                    action_input="ticket",
                    observation="A relevant document was found.",
                    prompt_tokens=10,
                    completion_tokens=10,
                    total_tokens=20,
                    estimated_cost_usd=0.001,
                ),
            )
            yield AgentStreamEvent(
                "trace",
                AgentDecision(
                    step=1,
                    thought="Search the knowledge base.",
                    action="knowledge_search",
                    action_input="ticket",
                    observation="A relevant document was found.",
                    prompt_tokens=10,
                    completion_tokens=10,
                    total_tokens=20,
                    estimated_cost_usd=0.001,
                ),
            )
            yield AgentStreamEvent(
                "graph",
                AgentGraphEvent(
                    node="decide",
                    status="completed",
                    step=1,
                    detail="Selected knowledge_search.",
                ),
            )
            yield AgentStreamEvent(
                "approval",
                AgentApprovalRequest(
                    thread_id="approval-test",
                    action="external_write",
                    target="ticket:1001",
                    summary="Update ticket 1001.",
                    reason="The Resolver proposed a consequential write.",
                    payload={"target": "ticket:1001"},
                ),
            )
            yield AgentStreamEvent(
                "done",
                AgentResponse(
                    answer="The agent completed.",
                    found=True,
                    decision_log=[],
                    status="completed",
                ),
            )

    monkeypatch.setenv(
        "LLM_TELEMETRY_DB",
        str(tmp_path / "agent-telemetry.sqlite"),
    )
    with TestClient(app, headers=AUTH_HEADERS) as client:
        app.state.agent_engine = FakeAgent()
        app.state.rag_engine = type(
            "FakeRAG",
            (),
            {"index": lambda self, records: None},
        )()
        response = client.post(
            "/agent/stream",
            json={"question": "A valid ticket description for agent."},
        )

    assert response.status_code == 200
    assert 'event: trace\ndata: {' in response.text
    assert '"thought": "Search the knowledge base."' in response.text
    assert 'event: graph\ndata: {' in response.text
    assert '"status": "completed"' in response.text
    assert 'event: approval\ndata: {' in response.text
    assert '"target": "ticket:1001"' in response.text
    assert 'event: done\ndata: {' in response.text
    assert '"status": "completed"' in response.text
    metrics = app.state.telemetry_store.agent_metrics()
    assert metrics["run_count"] == 1
    assert metrics["total_tokens"] == 20
    assert metrics["cost_usd"] == 0.001


def test_observability_endpoint_is_authenticated_and_returns_metrics(
    monkeypatch,
    tmp_path,
):
    monkeypatch.setenv(
        "LLM_TELEMETRY_DB",
        str(tmp_path / "observability.sqlite"),
    )
    with TestClient(app) as client:
        unauthorized = client.get("/observability")
        authorized = client.get("/observability?hours=24", headers=AUTH_HEADERS)

    assert unauthorized.status_code == 401
    assert authorized.status_code == 200
    assert authorized.json()["run_count"] == 0
    assert authorized.json()["total_tokens"] == 0


def test_chat_stream_preserves_partial_answer_on_failure():
    class FailingSummarizer:
        async def stream_answer(self, text):
            yield "Partial answer"
            raise RuntimeError("provider details should not leak")

    with TestClient(app, headers=AUTH_HEADERS) as client:
        app.state.summarizer = FailingSummarizer()
        response = client.post(
            "/chat/stream",
            json={"text": "A valid ticket description for streaming."},
        )

    assert response.status_code == 200
    assert 'event: token\ndata: "Partial answer"' in response.text
    assert (
        'event: error\ndata: {"detail": "The response stream failed.'
        in response.text
    )
    assert "provider details should not leak" not in response.text


def test_openapi_schema_is_published():
    with TestClient(app) as client:
        response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert "/health" in schema["paths"]
    assert "/ingest" in schema["paths"]
    assert "/documents" in schema["paths"]
    assert "/ask" in schema["paths"]
    assert "/agent/stream" in schema["paths"]
    assert "/observability" in schema["paths"]
    assert "/auth/validate" in schema["paths"]
    assert "/chat/stream" in schema["paths"]
    assert schema["components"]["securitySchemes"]["HTTPBearer"] == {
        "type": "http",
        "scheme": "bearer",
    }


def test_auth_validation_accepts_configured_bearer_token():
    with TestClient(app, headers=AUTH_HEADERS) as client:
        response = client.post("/auth/validate")

    assert response.status_code == 200
    assert response.json() == {"authenticated": True}


def test_protected_routes_reject_missing_bearer_token():
    with TestClient(app) as client:
        response = client.get("/documents")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_auth_validation_rejects_invalid_bearer_token():
    with TestClient(app, headers={"Authorization": "Bearer invalid"}) as client:
        response = client.post("/auth/validate")

    assert response.status_code == 401


def test_auth_validation_requires_server_configuration(monkeypatch):
    monkeypatch.delenv("ATLAS_AUTH_TOKEN")

    with TestClient(app) as client:
        response = client.post("/auth/validate")

    assert response.status_code == 503
    assert "not configured" in response.json()["detail"]
