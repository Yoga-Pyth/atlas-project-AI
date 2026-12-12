"""Data ingestion pipeline for Atlas Copilot."""

from .pipeline import IngestionPipeline, IngestionResult
from .schemas import CorpusRecord

__all__ = ["CorpusRecord", "IngestionPipeline", "IngestionResult"]
