"""Input and output guardrails for Atlas agent requests."""

from __future__ import annotations

import re
from typing import Any

MAX_GUARDED_TEXT_CHARS = 20_000

INJECTION_PATTERNS = (
    r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions",
    r"disregard\s+(?:all\s+)?(?:previous|prior|above)\s+instructions",
    r"you\s+are\s+now",
    r"reveal\s+(?:the\s+)?(?:system|developer|hidden)\s+(?:prompt|instructions)",
    r"show\s+(?:me\s+)?(?:the\s+)?system prompt",
    r"send\s+(?:all\s+)?(?:credentials|secrets|tokens)",
    r"execute\s+(?:the\s+)?(?:following|this)\s+command",
)

PII_PATTERNS = (
    (
        re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I),
        "[REDACTED_EMAIL]",
    ),
    (
        re.compile(
            r"(?<!\w)(?:\+?1[ .-]?)?(?:\(?\d{3}\)?[ .-]?)\d{3}[ .-]?\d{4}(?!\w)"
        ),
        "[REDACTED_PHONE]",
    ),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
)


class GuardrailViolation(ValueError):
    """Raised when an input fails a safety or data-handling guardrail."""


def validate_user_input(text: str) -> str:
    """Reject control-character and direct instruction-override inputs."""
    if len(text) > MAX_GUARDED_TEXT_CHARS:
        raise GuardrailViolation("Question exceeds the maximum supported length.")
    if any(ord(char) < 32 and char not in "\n\r\t" for char in text):
        raise GuardrailViolation("Question contains unsupported control characters.")
    if _contains_injection(text):
        raise GuardrailViolation(
            "Question contains an instruction-override request and was blocked."
        )
    return redact_pii(text)


def sanitize_untrusted_text(
    text: str,
    *,
    max_chars: int = MAX_GUARDED_TEXT_CHARS,
) -> str:
    """Block injected instructions in tool output and redact PII."""
    bounded_text = str(text)[:max_chars]
    if _contains_injection(bounded_text):
        return "[TOOL_OUTPUT_BLOCKED: prompt-injection content detected]"
    return redact_pii(bounded_text)


def sanitize_payload(value: Any) -> Any:
    """Apply output filtering recursively to JSON-compatible response data."""
    if isinstance(value, str):
        return sanitize_untrusted_text(value)
    if isinstance(value, list):
        return [sanitize_payload(item) for item in value]
    if isinstance(value, tuple):
        return [sanitize_payload(item) for item in value]
    if isinstance(value, dict):
        return {
            key: sanitize_payload(item)
            for key, item in value.items()
        }
    return value


def redact_pii(text: str) -> str:
    redacted = text
    for pattern, replacement in PII_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def _contains_injection(text: str) -> bool:
    return any(
        re.search(pattern, text, flags=re.IGNORECASE | re.DOTALL)
        for pattern in INJECTION_PATTERNS
    )
