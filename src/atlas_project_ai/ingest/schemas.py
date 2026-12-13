"""Pydantic schemas used to validate and normalize source records."""

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CorpusRecord(BaseModel):
    """One normalized record, regardless of its original source."""

    model_config = ConfigDict(str_strip_whitespace=True)

    id: str = Field(min_length=1)
    record_type: Literal["document", "ticket", "api_record"]
    title: str = Field(min_length=1)
    content: str = Field(min_length=1)
    source: str = Field(min_length=1)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("created_at")
    @classmethod
    def ensure_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value
