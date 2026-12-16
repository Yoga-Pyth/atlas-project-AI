"""Prompt templates with explicit versions and immutable defaults."""

from dataclasses import dataclass
from string import Formatter


@dataclass(frozen=True)
class PromptTemplate:
    """A named, versioned pair of system and user prompts."""

    name: str
    version: str
    system: str
    user_template: str
    description: str = ""

    def render(self, **variables: object) -> tuple[str, str]:
        """Render the system and user prompts safely."""

        required = {
            field_name
            for _, field_name, _, _ in Formatter().parse(self.user_template)
            if field_name
        }
        missing = required.difference(variables)
        if missing:
            raise KeyError(f"Missing prompt variables: {', '.join(sorted(missing))}")

        return self.system, self.user_template.format(**variables)


class PromptLibrary:
    """Registry for prompt names and versions."""

    def __init__(self) -> None:
        self._prompts: dict[tuple[str, str], PromptTemplate] = {}
        self._latest: dict[str, str] = {}

    def register(self, prompt: PromptTemplate) -> PromptTemplate:
        key = (prompt.name, prompt.version)
        if key in self._prompts:
            raise ValueError(
                f"Prompt already registered: {prompt.name}@{prompt.version}"
            )
        self._prompts[key] = prompt
        self._latest[prompt.name] = prompt.version
        return prompt

    def get(self, name: str, version: str | None = None) -> PromptTemplate:
        if version is None:
            version = self._latest.get(name)
            if version is None:
                raise KeyError(f"Unknown prompt: {name}")
        try:
            return self._prompts[(name, version)]
        except KeyError as exc:
            raise KeyError(f"Unknown prompt: {name}@{version}") from exc

    def list(self) -> tuple[PromptTemplate, ...]:
        return tuple(sorted(self._prompts.values(), key=lambda p: (p.name, p.version)))


EXTRACTION_PROMPT = PromptTemplate(
    name="ticket_extraction",
    version="1.0.0",
    description="Structured extraction of severity, category, entities, and summary.",
    system=(
        "You are Atlas Copilot, a support ticket analyst.\n"
        "Analyze the supplied support ticket and return only valid JSON.\n"
        "Use one of these severities: low, medium, high, critical.\n"
        "The JSON fields are severity, category, entities, and summary.\n"
        "Do not include markdown or explanations."
    ),
    user_template="Analyze this support ticket:\n\n{ticket}",
)

CHAT_QA_PROMPT = PromptTemplate(
    name="chat_qa",
    version="1.0.0",
    description="Concise question answering using supplied support context.",
    system=(
        "You are Atlas Copilot, a support and knowledge assistant.\n"
        "Answer the question clearly and concisely using only the supplied context.\n"
        "If the context is insufficient, say that you do not have enough information."
    ),
    user_template="Context:\n{context}\n\nQuestion:\n{question}",
)

PROMPT_LIBRARY = PromptLibrary()
PROMPT_LIBRARY.register(EXTRACTION_PROMPT)
PROMPT_LIBRARY.register(CHAT_QA_PROMPT)
