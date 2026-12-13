import httpx

from atlas_project_ai.ingest.api_loader import load_api_records


def test_api_loader_pagination_and_bad_record(monkeypatch):
    pages = {
        "https://example.test/items": {
            "results": [
                {"id": 1, "title": "First", "content": "One"},
                {"id": 2, "title": "", "content": "Bad title"},
            ],
            "next": "/page2",
        },
        "https://example.test/page2": {
            "data": [{"id": 3, "title": "Third", "description": "Three"}],
            "next": None,
        },
    }

    def fake_get(self, url, **kwargs):
        request = httpx.Request("GET", url)
        return httpx.Response(200, json=pages[str(url)], request=request)

    monkeypatch.setattr(httpx.Client, "get", fake_get)
    records, errors = load_api_records("https://example.test/items")
    assert [record.id for record in records] == ["api:1", "api:3"]
    assert len(errors) == 1


def test_api_timeout_is_reported(monkeypatch):
    def fake_get(self, url, **kwargs):
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr(httpx.Client, "get", fake_get)
    records, errors = load_api_records(
        "https://example.test/items", max_retries=1, backoff_factor=0
    )
    assert records == []
    assert "failed after retries" in errors[0]


def test_api_loader_rejects_cross_origin_pagination(monkeypatch):
    requested_urls = []

    def fake_get(self, url, **kwargs):
        requested_urls.append(str(url))
        request = httpx.Request("GET", url)
        return httpx.Response(
            200,
            json={"results": [], "next": "https://other.example/collect"},
            request=request,
        )

    monkeypatch.setattr(httpx.Client, "get", fake_get)
    records, errors = load_api_records("https://example.test/items", token="secret")

    assert records == []
    assert requested_urls == ["https://example.test/items"]
    assert "configured origin" in errors[0]


def test_api_loader_reports_non_object_page(monkeypatch):
    def fake_get(self, url, **kwargs):
        request = httpx.Request("GET", url)
        return httpx.Response(200, json=[], request=request)

    monkeypatch.setattr(httpx.Client, "get", fake_get)
    records, errors = load_api_records("https://example.test/items")

    assert records == []
    assert "JSON object" in errors[0]
