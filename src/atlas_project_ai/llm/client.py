"""Provider-neutral LLM client interface."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ModelReply:
    """Represents the response returned by an LLM provider."""

    content: str
    prompt_tokens: int
    completion_tokens: int
    model: str


class LLMProvider(Protocol):
    """Interface that all LLM providers must implement."""

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int,
    ) -> ModelReply:
        """Generate a response using the configured LLM provider."""
        ...
