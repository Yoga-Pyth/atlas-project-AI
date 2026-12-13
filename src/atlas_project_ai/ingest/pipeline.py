"""Orchestrate all ingestion sources into one clean corpus."""

from dataclasses import dataclass
from pathlib import Path

from atlas_project_ai.ingest.api_loader import load_api_records
from atlas_project_ai.ingest.csv_loader import load_tickets
from atlas_project_ai.ingest.markdown_loader import load_markdown
from atlas_project_ai.ingest.quality import QualityReport, check_quality, deduplicate
from atlas_project_ai.ingest.schemas import CorpusRecord


@dataclass
class IngestionResult:
    records: list[CorpusRecord]
    errors: list[str]
    quality: QualityReport


class IngestionPipeline:
    def __init__(
        self,
        markdown_dir: str | Path,
        csv_path: str | Path,
        api_url: str | None = None,
        api_token: str | None = None,
        timeout: float = 10.0,
        max_retries: int = 3,
    ) -> None:
        self.markdown_dir = markdown_dir
        self.csv_path = csv_path
        self.api_url = api_url
        self.api_token = api_token
        self.timeout = timeout
        self.max_retries = max_retries

    def run(self) -> IngestionResult:
        records: list[CorpusRecord] = []
        errors: list[str] = []
        markdown, markdown_errors = load_markdown(self.markdown_dir)
        tickets, csv_errors = load_tickets(self.csv_path)
        records.extend(markdown)
        records.extend(tickets)
        errors.extend(markdown_errors)
        errors.extend(csv_errors)
        if self.api_url:
            api_records, api_errors = load_api_records(
                self.api_url,
                token=self.api_token,
                timeout=self.timeout,
                max_retries=self.max_retries,
            )
            records.extend(api_records)
            errors.extend(api_errors)
        records = deduplicate(records)
        return IngestionResult(
            records=records, errors=errors, quality=check_quality(records)
        )
