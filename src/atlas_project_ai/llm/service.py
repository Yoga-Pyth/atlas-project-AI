"""Reliable LLM summarization service."""

import json
from collections.abc import AsyncIterator
from uuid import uuid4

import httpx
from pydantic import ValidationError

from atlas.prompts import CHAT_QA_PROMPT, EXTRACTION_PROMPT
from atlas_project_ai.guardrails import sanitize_payload, validate_user_input
from atlas_project_ai.llm.client import LLMProvider, ModelReply
from atlas_project_ai.llm.schemas import SummaryResult
from atlas_project_ai.llm.telemetry import TelemetryStore

SYSTEM_PROMPT = EXTRACTION_PROMPT.system


class SummarizationError(Exception):
    """Base exception for summarization errors."""


class CostLimitExceeded(SummarizationError):
    """Raised when the model cost exceeds the configured limit."""


class InvalidModelOutput(SummarizationError):
    """Raised when the model returns invalid output."""


class Summarizer:
    """Summarize support tickets and record model usage."""

    def __init__(
        self,
        provider: LLMProvider,
        telemetry: TelemetryStore,
        *,
        model: str,
        cost_cap_usd: float = 0.02,
        input_usd_per_million: float = 0.15,
        output_usd_per_million: float = 0.60,
        max_output_tokens: int = 500,
        max_attempts: int = 2,
    ) -> None:
        if cost_cap_usd <= 0:
            raise ValueError("Cost cap must be positive")
        if max_attempts not in (1, 2):
            raise ValueError("Maximum attempts must be 1 or 2")

        self.provider = provider
        self.telemetry = telemetry
        self.model = model
        self.cost_cap_usd = cost_cap_usd
        self.input_rate = input_usd_per_million
        self.output_rate = output_usd_per_million
        self.max_output_tokens = max_output_tokens
        self.max_attempts = max_attempts

    def calculate_cost(
        self,
        prompt_tokens: int,
        completion_tokens: int,
    ) -> float:
        """Calculate model usage cost in USD."""
        input_cost = prompt_tokens * self.input_rate / 1_000_000
        output_cost = completion_tokens * self.output_rate / 1_000_000
        return input_cost + output_cost

    async def stream_answer(self, text: str) -> AsyncIterator[str]:
        """Stream a plain-language answer for the interactive chat UI."""
        system_prompt, user_prompt = CHAT_QA_PROMPT.render(
            context="No external document context is attached.",
            question=validate_user_input(text),
        )
        async for token in self.provider.stream(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_tokens=1000,
        ):
            yield token

    async def summarize(
        self,
        text: str,
        ticket_id: str | None = None,
    ) -> dict:
        request_id = str(uuid4())
        safe_text = validate_user_input(text)
        safe_ticket_id = (
            validate_user_input(ticket_id)
            if ticket_id is not None
            else None
        )
        estimated_input_tokens = max(1, (len(safe_text) + 3) // 4) + 120
        estimated_cost = self.calculate_cost(
            estimated_input_tokens,
            self.max_output_tokens,
        )

        if estimated_cost > self.cost_cap_usd:
            self.telemetry.record(
                request_id=request_id,
                ticket_id=safe_ticket_id,
                model=self.model,
                prompt_tokens=0,
                completion_tokens=0,
                cost_usd=0.0,
                status="rejected_cost_cap",
                attempts=0,
                error="Estimated model cost exceeds limit",
            )
            raise CostLimitExceeded("Estimated model cost exceeds configured limit")

        _, prompt = EXTRACTION_PROMPT.render(ticket=safe_text)
        total_prompt_tokens = 0
        total_completion_tokens = 0
        last_error = "Invalid model response"

        for attempts in range(1, self.max_attempts + 1):
            try:
                try:
                    reply: ModelReply = await self.provider.generate(
                        system_prompt=SYSTEM_PROMPT,
                        user_prompt=prompt,
                        max_tokens=self.max_output_tokens,
                    )
                except httpx.TimeoutException as exc:
                    self.telemetry.record(
                        request_id=request_id,
                        ticket_id=safe_ticket_id,
                        model=self.model,
                        prompt_tokens=total_prompt_tokens,
                        completion_tokens=total_completion_tokens,
                        cost_usd=self.calculate_cost(
                            total_prompt_tokens, total_completion_tokens
                        ),
                        status="timeout",
                        attempts=attempts,
                        error="LLM request timed out",
                    )
                    raise TimeoutError("LLM request timed out") from exc
                except httpx.HTTPError as exc:
                    self.telemetry.record(
                        request_id=request_id,
                        ticket_id=safe_ticket_id,
                        model=self.model,
                        prompt_tokens=total_prompt_tokens,
                        completion_tokens=total_completion_tokens,
                        cost_usd=self.calculate_cost(
                            total_prompt_tokens, total_completion_tokens
                        ),
                        status="provider_error",
                        attempts=attempts,
                        error="LLM provider request failed",
                    )
                    raise SummarizationError("LLM provider request failed") from exc
                total_prompt_tokens += reply.prompt_tokens
                total_completion_tokens += reply.completion_tokens
                cost = self.calculate_cost(
                    total_prompt_tokens,
                    total_completion_tokens,
                )

                if cost > self.cost_cap_usd:
                    raise CostLimitExceeded(
                        "Actual model cost exceeded configured limit"
                    )

                result = SummaryResult.model_validate(json.loads(reply.content))
                result = SummaryResult.model_validate(
                    sanitize_payload(result.model_dump(mode="json"))
                )
                self.telemetry.record(
                    request_id=request_id,
                    ticket_id=safe_ticket_id,
                    model=reply.model,
                    prompt_tokens=total_prompt_tokens,
                    completion_tokens=total_completion_tokens,
                    cost_usd=cost,
                    status="success",
                    attempts=attempts,
                )
                return {
                    "request_id": request_id,
                    **result.model_dump(mode="json"),
                    "usage": {
                        "prompt_tokens": total_prompt_tokens,
                        "completion_tokens": total_completion_tokens,
                        "total_tokens": (total_prompt_tokens + total_completion_tokens),
                        "cost_usd": round(cost, 8),
                        "attempts": attempts,
                    },
                }
            except CostLimitExceeded as exc:
                self.telemetry.record(
                    request_id=request_id,
                    ticket_id=safe_ticket_id,
                    model=self.model,
                    prompt_tokens=total_prompt_tokens,
                    completion_tokens=total_completion_tokens,
                    cost_usd=self.calculate_cost(
                        total_prompt_tokens,
                        total_completion_tokens,
                    ),
                    status="rejected_cost_cap",
                    attempts=attempts,
                    error=str(exc),
                )
                raise
            except (json.JSONDecodeError, ValidationError, KeyError, TypeError) as exc:
                last_error = str(exc)
                prompt += (
                    "\n\nYour previous response was invalid. "
                    "Return valid JSON containing all required fields."
                )

        final_cost = self.calculate_cost(
            total_prompt_tokens,
            total_completion_tokens,
        )
        self.telemetry.record(
            request_id=request_id,
            ticket_id=safe_ticket_id,
            model=self.model,
            prompt_tokens=total_prompt_tokens,
            completion_tokens=total_completion_tokens,
            cost_usd=final_cost,
            status="invalid_output",
            attempts=self.max_attempts,
            error=last_error[:500],
        )
        raise InvalidModelOutput("Model returned invalid output after retry")
