
"""Tests for Atlas Copilot LLM schemas."""

import pytest
from pydantic import ValidationError

from atlas_project_ai.llm.schemas import (
    Severity,
    SummarizeRequest,
    SummaryResult,
    TokenUsage,
)


def test_valid_summary_result():
    """Test a valid structured summary."""

    result = SummaryResult(
        severity="high",
        category="billing",
        entities=["invoice", "customer"],
        summary="Customer was charged twice for the same invoice.",
    )

    assert result.severity == Severity.HIGH
    assert result.category == "billing"
    assert len(result.entities) == 2
    assert "charged twice" in result.summary


def test_valid_severity_values():
    """Test supported severity values."""

    assert Severity.LOW == "low"
    assert Severity.MEDIUM == "medium"
    assert Severity.HIGH == "high"
    assert Severity.CRITICAL == "critical"


def test_invalid_severity():
    """Test rejection of unsupported severity."""

    with pytest.raises(ValidationError):
        SummaryResult(
            severity="urgent",
            category="billing",
            entities=[],
            summary="Customer reports a billing issue.",
        )


def test_missing_required_field():
    """Test rejection when required fields are missing."""

    with pytest.raises(ValidationError):
        SummaryResult(
            category="billing",
            entities=[],
            summary="Customer reports a billing issue.",
        )


def test_empty_entities_are_allowed():
    """Entities can be an empty list."""

    result = SummaryResult(
        severity="low",
        category="general",
        entities=[],
        summary="Customer requested general information.",
    )

    assert result.entities == []


def test_valid_summarize_request():
    """Test a valid ticket request."""

    request = SummarizeRequest(
        ticket_id="TICKET-101",
        text="Customer cannot log in to their account.",
    )

    assert request.ticket_id == "TICKET-101"
    assert request.text.startswith("Customer")


def test_blank_ticket_text_is_rejected():
    """Test rejection of blank ticket text."""

    with pytest.raises(ValidationError):
        SummarizeRequest(text="          ")


def test_short_ticket_text_is_rejected():
    """Test rejection of text below minimum length."""

    with pytest.raises(ValidationError):
        SummarizeRequest(text="Help")


def test_token_usage():
    """Test total token calculation."""

    usage = TokenUsage(
        prompt_tokens=100,
        completion_tokens=50,
    )

    assert usage.total_tokens == 150
