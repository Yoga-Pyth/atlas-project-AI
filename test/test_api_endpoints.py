from fastapi.testclient import TestClient

from atlas_project_ai.api.main import app, service


def test_health_endpoint():
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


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
    with TestClient(app) as client:
        response = client.get("/documents?limit=5&offset=0")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 0
    assert body["limit"] == 5
    assert isinstance(body["documents"], list)


def test_documents_reject_invalid_limit():
    with TestClient(app) as client:
        response = client.get("/documents?limit=500")
    assert response.status_code == 422


def test_ingest_without_refresh_requires_previous_result():
    service.last_result = None
    service.last_ingest_at = None

    with TestClient(app) as client:
        response = client.post("/ingest", json={"refresh": False})

    assert response.status_code == 409


def test_summarize_explains_missing_llm_configuration(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)

    with TestClient(app) as client:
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
            yield "answer."

    with TestClient(app) as client:
        app.state.summarizer = FakeSummarizer()
        response = client.post(
            "/chat/stream",
            json={"text": "A valid ticket description for streaming."},
        )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert 'event: token\ndata: "A streamed "' in response.text
    assert 'event: token\ndata: "answer."' in response.text
    assert 'event: done\ndata: ""' in response.text


def test_chat_stream_preserves_partial_answer_on_failure():
    class FailingSummarizer:
        async def stream_answer(self, text):
            yield "Partial answer"
            raise RuntimeError("provider details should not leak")

    with TestClient(app) as client:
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
    assert "/health" in response.json()["paths"]
    assert "/ingest" in response.json()["paths"]
    assert "/documents" in response.json()["paths"]
    assert "/chat/stream" in response.json()["paths"]
