"""Versioned prompt library and golden-set utilities."""

from .library import (
    CHAT_QA_PROMPT,
    EXTRACTION_PROMPT,
    PROMPT_LIBRARY,
    PromptLibrary,
    PromptTemplate,
)
from .regression import (
    GoldenCase,
    GoldenSet,
    RegressionMetrics,
    RegressionResult,
    load_golden_set,
    run_regression,
    score_golden_set,
)

__all__ = [
    "CHAT_QA_PROMPT",
    "EXTRACTION_PROMPT",
    "PROMPT_LIBRARY",
    "GoldenCase",
    "GoldenSet",
    "PromptLibrary",
    "PromptTemplate",
    "RegressionMetrics",
    "RegressionResult",
    "load_golden_set",
    "run_regression",
    "score_golden_set",
]

Prompt = PromptTemplate
PromptRegistry = PromptLibrary
