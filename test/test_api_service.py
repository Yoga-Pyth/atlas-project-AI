from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from atlas_project_ai.api.service import AtlasService
from atlas_project_ai.ingest.schemas import CorpusRecord


@pytest.mark.asyncio
async def test_service_runs_ingestion_and_stores_records(monkeypatch):
    record = CorpusRecord(
        id="doc:1",
        record_type="document",
        title="Guide",
        content="Some content",
        source="test",
        created_at=datetime.now(timezone.utc),
    )

    class FakePipeline:
        def run(self):
            return SimpleNamespace(
                records=[record],
                quality=SimpleNamespace(passed=True, source_counts={"document": 1}),
                errors=[],
            )

    service = AtlasService()
    monkeypatch.setattr(service, "_pipeline", lambda: FakePipeline())
    result = await service.ingest()
    assert len(result.records) == 1
    assert service.documents[0].id == "doc:1"
    assert service.last_result is result


@pytest.mark.asyncio
async def test_documents_pagination():
    service = AtlasService()
    total, docs = service.get_documents(limit=10, offset=0)
    assert total == 0
    assert docs == []
