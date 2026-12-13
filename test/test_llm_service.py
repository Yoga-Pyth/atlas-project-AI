"""Tests for Atlas Copilot LLM summarization service."""

import json

import httpx
import pytest

from atlas_project_ai.llm.client import ModelReply
from atlas_project_ai.llm.providers import OpenAICompatibleProvider
from atlas_project_ai.llm.service import (
    CostLimitExceeded,
    InvalidModelOutput,
    SummarizationError,
    Summarizer,
)
from atlas_project_ai.llm.telemetry import TelemetryStore


class FakeProvider:
    """Mock LLM provider for testing."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    async def generate(
        self,
        *,
        system_prompt,
        user_prompt,
        max_tokens,
    ):
        """Return a simulated model response."""

        self.calls += 1

        content = self.responses.pop(0)

        return ModelReply(
            content=content,
            prompt_tokens=100,
            completion_tokens=40,
            model="fake-model",
        )


class FailingProvider:
    def __init__(self, error: Exception):
        self.error = error

    async def generate(self, *, system_prompt, user_prompt, max_tokens):
        raise self.error


VALID_RESPONSE = json.dumps(
    {
        "severity": "high",
        "category": "billing",
        "entities": ["invoice", "customer"],
        "summary": (
            "Customer was charged twice for the same invoice and requests a refund."
        ),
    }
)


@pytest.mark.asyncio
async def test_openai_provider_streams_content_deltas(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            pass

        async def aiter_lines(self):
            yield 'data: {"choices":[{"delta":{"role":"assistant"}}]}'
            yield 'data: {"choices":[{"delta":{"content":"Hello "}}]}'
            yield 'data: {"choices":[{"delta":{"content":"Atlas"}}]}'
            yield "data: [DONE]"

    class ResponseContext:
        async def __aenter__(self):
            return FakeResponse()

        async def __aexit__(self, *args):
            pass

    class FakeClient:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        def stream(self, method, url, *, headers, json):
            assert method == "POST"
            assert url == "https://llm.example.test/v1/chat/completions"
            assert headers["Authorization"] == "Bearer test-key"
            assert json["stream"] is True
            return ResponseContext()

    monkeypatch.setattr(
        "atlas_project_ai.llm.providers.httpx.AsyncClient",
        FakeClient,
    )
    provider = OpenAICompatibleProvider(
        api_key="test-key",
        model="fake-model",
        base_url="https://llm.example.test/v1",
    )

    tokens = [
        token
        async for token in provider.stream(
            system_prompt="system",
            user_prompt="hello",
            max_tokens=20,
        )
    ]

    assert tokens == ["Hello ", "Atlas"]


@pytest.fixture
def telemetry(tmp_path):
    """Create a temporary telemetry database."""

    return TelemetryStore(str(tmp_path / "telemetry.db"))


@pytest.mark.asyncio
async def test_successful_summarization(telemetry):
    """Test successful ticket summarization."""

    provider = FakeProvider([VALID_RESPONSE])

    summarizer = Summarizer(
        provider=provider,
        telemetry=telemetry,
        model="fake-model",
    )

    result = await summarizer.summarize(
        "Customer reports duplicate billing for an invoice."
    )

    assert result["severity"] == "high"
    assert result["category"] == "billing"
    assert result["usage"]["total_tokens"] == 140
    assert result["usage"]["attempts"] == 1

    assert provider.calls == 1


@pytest.mark.asyncio
async def test_invalid_json_retries_once(telemetry):
    """Test retry when the model returns invalid JSON."""

    provider = FakeProvider(
        [
            "This is not valid JSON",
            VALID_RESPONSE,
        ]
    )

    summarizer = Summarizer(
        provider=provider,
        telemetry=telemetry,
        model="fake-model",
    )

    result = await summarizer.summarize(
        "Customer reports duplicate billing for an invoice."
    )

    assert result["severity"] == "high"
    assert result["usage"]["attempts"] == 2

    assert provider.calls == 2


@pytest.mark.asyncio
async def test_repeated_invalid_output_fails(telemetry):
    """Test failure after maximum retry attempts."""

    provider = FakeProvider(
        [
            "Invalid JSON response",
            "Still invalid JSON",
        ]
    )

    summarizer = Summarizer(
        provider=provider,
        telemetry=telemetry,
        model="fake-model",
    )

    with pytest.raises(InvalidModelOutput):
        await summarizer.summarize("Customer reports duplicate billing for an invoice.")

    assert provider.calls == 2


@pytest.mark.asyncio
async def test_cost_cap_rejection(telemetry):
    """Test rejection when estimated cost exceeds the limit."""

    provider = FakeProvider([VALID_RESPONSE])

    summarizer = Summarizer(
        provider=provider,
        telemetry=telemetry,
        model="fake-model",
        cost_cap_usd=0.0000001,
    )

    with pytest.raises(CostLimitExceeded):
        await summarizer.summarize("Customer reports duplicate billing for an invoice.")

    # Provider should not be called.
    assert provider.calls == 0


@pytest.mark.asyncio
async def test_token_and_cost_calculation(telemetry):
    """Test prompt and completion token tracking."""

    provider = FakeProvider([VALID_RESPONSE])

    summarizer = Summarizer(
        provider=provider,
        telemetry=telemetry,
        model="fake-model",
    )

    result = await summarizer.summarize(
        "Customer reports duplicate billing for an invoice."
    )

    assert result["usage"]["prompt_tokens"] == 100
    assert result["usage"]["completion_tokens"] == 40

    assert result["usage"]["total_tokens"] == 140

    assert result["usage"]["cost_usd"] > 0


@pytest.mark.asyncio
async def test_provider_timeout_is_translated(telemetry):
    request = httpx.Request("POST", "https://llm.example.test/chat/completions")
    summarizer = Summarizer(
        provider=FailingProvider(httpx.ReadTimeout("timed out", request=request)),
        telemetry=telemetry,
        model="fake-model",
    )

    with pytest.raises(TimeoutError, match="LLM request timed out"):
        await summarizer.summarize("Customer reports duplicate billing.")


@pytest.mark.asyncio
async def test_provider_network_error_is_translated(telemetry):
    request = httpx.Request("POST", "https://llm.example.test/chat/completions")
    summarizer = Summarizer(
        provider=FailingProvider(httpx.ConnectError("offline", request=request)),
        telemetry=telemetry,
        model="fake-model",
    )

    with pytest.raises(SummarizationError, match="LLM provider request failed"):
        await summarizer.summarize("Customer reports duplicate billing.")
