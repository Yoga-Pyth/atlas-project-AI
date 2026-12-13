"""Validated HTTP request and response contracts."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from atlas_project_ai.ingest.schemas import CorpusRecord


class IngestRequest(BaseModel):
    """Request to run the configured ingestion sources."""

    model_config = ConfigDict(str_strip_whitespace=True)
    refresh: bool = Field(
        default=True, description="Run ingestion and replace the in-memory corpus."
    )


class IngestResponse(BaseModel):
    success: bool
    records_loaded: int
    errors_count: int
    quality_passed: bool
    source_counts: dict[str, int]
    errors: list[str] = Field(default_factory=list)
    completed_at: datetime


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str


class DocumentsResponse(BaseModel):
    total: int
    limit: int
    offset: int
    documents: list[CorpusRecord]
