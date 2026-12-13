"""Corpus-level data-quality checks."""

from collections import Counter
from dataclasses import dataclass

from atlas_project_ai.ingest.schemas import CorpusRecord


@dataclass
class QualityReport:
    total_records: int
    duplicate_ids: list[str]
    empty_content_ids: list[str]
    source_counts: dict[str, int]
    passed: bool


def check_quality(records: list[CorpusRecord]) -> QualityReport:
    counts = Counter(record.id for record in records)
    duplicates = sorted(record_id for record_id, count in counts.items() if count > 1)
    empty = sorted(record.id for record in records if not record.content.strip())
    source_counts = dict(Counter(record.record_type for record in records))
    return QualityReport(
        total_records=len(records),
        duplicate_ids=duplicates,
        empty_content_ids=empty,
        source_counts=source_counts,
        passed=not duplicates and not empty,
    )


def deduplicate(records: list[CorpusRecord]) -> list[CorpusRecord]:
    """Keep the first occurrence of each normalized ID."""
    result: list[CorpusRecord] = []
    seen: set[str] = set()
    for record in records:
        if record.id not in seen:
            result.append(record)
            seen.add(record.id)
    return result
