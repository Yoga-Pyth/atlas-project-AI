"""Application service coordinating async requests and synchronous ingestion."""

import asyncio
import os
from datetime import datetime, timezone
from pathlib import Path

from atlas_project_ai.ingest.pipeline import IngestionPipeline, IngestionResult
from atlas_project_ai.ingest.schemas import CorpusRecord


class AtlasService:
    def __init__(
        self,
        max_concurrency: int = 2,
        max_attempts: int = 2,
        retry_delay: float = 0.5,
    ) -> None:
        self.semaphore = asyncio.Semaphore(max(1, max_concurrency))
        self.max_attempts = max(1, max_attempts)
        self.retry_delay = max(0.0, retry_delay)
        self.documents: list[CorpusRecord] = []
        self.last_ingest_at: datetime | None = None
        self.last_result: IngestionResult | None = None

    def _pipeline(self) -> IngestionPipeline:
        return IngestionPipeline(
            markdown_dir=Path(os.getenv("ATLAS_MARKDOWN_DIR", "data/markdown")),
            csv_path=Path(os.getenv("ATLAS_TICKETS_CSV", "data/tickets.csv")),
            api_url=os.getenv("ATLAS_API_URL") or None,
            api_token=os.getenv("ATLAS_API_TOKEN") or None,
            timeout=float(os.getenv("ATLAS_API_TIMEOUT", "10")),
            max_retries=int(os.getenv("ATLAS_API_MAX_RETRIES", "3")),
        )

    async def ingest(self) -> IngestionResult:
        async with self.semaphore:
            last_error = None
            for attempt in range(self.max_attempts):
                try:
                    result = await asyncio.to_thread(self._pipeline().run)
                    self.documents = result.records
                    self.last_ingest_at = datetime.now(timezone.utc)
                    self.last_result = result
                    return result
                except Exception as exc:
                    last_error = exc
                    if attempt + 1 < self.max_attempts:
                        await asyncio.sleep(self.retry_delay * (2**attempt))
            raise RuntimeError(
                f"Ingestion failed after {self.max_attempts} attempts: {last_error}"
            ) from last_error

    def get_documents(
        self,
        limit: int,
        offset: int,
        record_type: str | None = None,
    ) -> tuple[int, list[CorpusRecord]]:
        filtered = self.documents
        if record_type:
            filtered = [doc for doc in filtered if doc.record_type == record_type]
        return len(filtered), filtered[offset : offset + limit]
