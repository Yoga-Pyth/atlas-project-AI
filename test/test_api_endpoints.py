from fastapi.testclient import TestClient
from atlas_project_ai.api.main import app

def test_health_endpoint():
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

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

def test_openapi_schema_is_published():
    with TestClient(app) as client:
        response = client.get("/openapi.json")
    assert response.status_code == 200
    assert "/health" in response.json()["paths"]
    assert "/ingest" in response.json()["paths"]
    assert "/documents" in response.json()["paths"]
