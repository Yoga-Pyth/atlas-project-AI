from datetime import datetime, timezone

from atlas_project_ai.ingest.quality import check_quality, deduplicate
from atlas_project_ai.ingest.schemas import CorpusRecord


def record(record_id: str) -> CorpusRecord:
    return CorpusRecord(
        id=record_id,
        record_type="document",
        title="Title",
        content="Content",
        source="test",
        created_at=datetime.now(timezone.utc),
    )


def test_quality_detects_duplicate_ids():
    report = check_quality([record("a"), record("a")])
    assert report.passed is False
    assert report.duplicate_ids == ["a"]


def test_deduplicate_keeps_first_record():
    assert len(deduplicate([record("a"), record("a")])) == 1
