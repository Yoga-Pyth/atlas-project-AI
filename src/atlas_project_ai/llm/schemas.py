"""Pydantic schemas for Atlas Copilot LLM responses."""

from enum import Enum

from pydantic import BaseModel, Field, field_validator


class Severity(str, Enum):
    """Possible support ticket severity levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class SummarizeRequest(BaseModel):
    """Input schema for ticket summarization."""

    ticket_id: str | None = None

    text: str = Field(
        min_length=10,
        max_length=20000,
        description="Support ticket text",
    )

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Ticket text cannot be empty")
        return value.strip()


class SummaryResult(BaseModel):
    """Expected structured response from the LLM."""

    severity: Severity

    category: str = Field(
        min_length=2,
        max_length=80,
    )

    entities: list[str] = Field(
        default_factory=list,
        max_length=30,
    )

    summary: str = Field(
        min_length=10,
        max_length=1000,
    )

    @field_validator("category", "summary")
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Field cannot be empty")
        return value.strip()


class TokenUsage(BaseModel):
    """LLM token usage information."""

    prompt_tokens: int = Field(ge=0)

    completion_tokens: int = Field(ge=0)

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens
