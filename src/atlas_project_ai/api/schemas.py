"""Validated HTTP request and response contracts."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from atlas_project_ai.guardrails import validate_user_input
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


class AgentMetricsResponse(BaseModel):
    window_hours: int
    run_count: int
    average_latency_ms: float
    p95_latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float
    statuses: dict[str, int]


class DocumentsResponse(BaseModel):
    total: int
    limit: int
    offset: int
    documents: list[CorpusRecord]


class AskRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=10, max_length=20_000)
    record_type: Literal["document", "ticket", "api_record"] | None = None
    source: str | None = Field(default=None, max_length=500)
    conversation_id: str | None = Field(default=None, max_length=128)
    interrupt: bool = False
    resume: bool = False
    resume_interrupt: bool = False
    approval: bool | None = None

    @field_validator("question")
    @classmethod
    def apply_input_guardrails(cls, value: str) -> str:
        return validate_user_input(value)


class ClearMemoryRequest(BaseModel):
    conversation_id: str = Field(min_length=1, max_length=128)


class SourceCitation(BaseModel):
    number: int = Field(ge=1)
    id: str
    title: str
    source: str
    record_type: Literal["document", "ticket", "api_record"]
    chunk_index: int = Field(ge=0)
    url: str | None = None


class AskResponse(BaseModel):
    answer: str
    found: bool
    sources: list[SourceCitation] = Field(default_factory=list)


class AgentDecision(BaseModel):
    step: int = Field(ge=1)
    thought: str
    action: Literal[
        "knowledge_search",
        "ticket_lookup",
        "calculator",
        "final",
        "error",
    ]
    action_input: str
    observation: str
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)
    estimated_cost_usd: float = Field(ge=0)
    termination_reason: str | None = None
    answer: str | None = None
    retry_count: int = Field(default=0, ge=0)


class AgentGraphEvent(BaseModel):
    node: Literal[
        "decide",
        "execute_tool",
        "retry_tool",
        "finalize",
        "supervisor",
        "researcher",
        "resolver",
        "writer",
        "approval_gate",
        "external_write",
    ]
    status: Literal[
        "started",
        "completed",
        "failed",
        "interrupted",
        "resumed",
        "retrying",
        "awaiting_approval",
        "approved",
        "denied",
    ]
    step: int = Field(ge=0)
    detail: str


class AgentApprovalRequest(BaseModel):
    thread_id: str
    action: str
    target: str
    summary: str
    reason: str
    payload: dict[str, object]


class AgentResponse(BaseModel):
    answer: str
    found: bool
    sources: list[SourceCitation] = Field(default_factory=list)
    decision_log: list[AgentDecision] = Field(default_factory=list)
    status: Literal[
        "completed",
        "budget_exhausted",
        "failed",
        "interrupted",
        "awaiting_approval",
        "approval_denied",
    ]
