"""Golden-set loading and prompt regression scoring."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class GoldenCase:
    id: str
    task: str
    input: str | dict[str, str]
    expected: str | dict[str, Any]


@dataclass(frozen=True)
class GoldenSet:
    cases: tuple[GoldenCase, ...]

    def __iter__(self):
        return iter(self.cases)

    def __len__(self) -> int:
        return len(self.cases)


@dataclass(frozen=True)
class RegressionMetrics:
    accuracy: float
    latency_ms: float
    cost_usd: float


@dataclass(frozen=True)
class RegressionResult:
    prompt_version: str
    metrics: RegressionMetrics
    case_scores: dict[str, float]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_golden_set(path: str | Path | None = None) -> GoldenSet:
    if path is None:
        path = Path(__file__).with_name("golden_set.json")
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    cases = tuple(GoldenCase(**case) for case in data)
    if not cases:
        raise ValueError("Golden set must contain at least one case")
    return GoldenSet(cases)


def _normalize(value: Any) -> str:
    if isinstance(value, dict):
        return json.dumps(value, sort_keys=True, ensure_ascii=False)
    return str(value).strip().lower()


def case_accuracy(case: GoldenCase, actual: Any) -> float:
    if case.task == "extraction":
        if isinstance(actual, str):
            try:
                actual = json.loads(actual)
            except json.JSONDecodeError:
                return 0.0
        if not isinstance(actual, dict) or not isinstance(case.expected, dict):
            return 0.0
        fields = ("severity", "category", "summary")
        field_scores = [
            float(_normalize(actual.get(field)) == _normalize(case.expected.get(field)))
            for field in fields
        ]
        expected_entities = {
            str(entity).lower() for entity in case.expected.get("entities", [])
        }
        actual_entities = {
            str(entity).lower() for entity in actual.get("entities", [])
        } if isinstance(actual.get("entities"), list) else set()
        entity_score = (
            float(actual_entities == expected_entities)
            if expected_entities or actual_entities
            else 1.0
        )
        return sum([*field_scores, entity_score]) / 4

    if not isinstance(actual, str):
        return 0.0
    actual_text = actual.lower()
    expected_text = str(case.expected).lower()
    if expected_text in actual_text:
        return 1.0
    expected_tokens = {token for token in expected_text.split() if len(token) > 4}
    if not expected_tokens:
        return 0.0
    actual_tokens = set(actual_text.split())
    return len(expected_tokens.intersection(actual_tokens)) / len(expected_tokens)


Runner = Callable[[GoldenCase], Any | Awaitable[Any]]


def _to_sync_result(runner: Runner, case: GoldenCase) -> Any:
    result = runner(case)
    if isinstance(result, Awaitable):
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(result)
        return loop.run_until_complete(result)
    return result


def score_golden_set(
    golden_set: GoldenSet,
    runner: Runner,
    *,
    prompt_version: str = "unknown",
    cost_usd_per_case: float = 0.0,
) -> RegressionResult:
    """Score a runner over a golden set."""

    case_scores: dict[str, float] = {}
    elapsed_ms: list[float] = []

    for case in golden_set:
        started = time.perf_counter()
        actual = _to_sync_result(runner, case)
        elapsed_ms.append((time.perf_counter() - started) * 1000)
        case_scores[case.id] = case_accuracy(case, actual)

    average_accuracy = sum(case_scores.values()) / len(case_scores)
    average_latency = sum(elapsed_ms) / len(elapsed_ms)
    return RegressionResult(
        prompt_version=prompt_version,
        metrics=RegressionMetrics(
            accuracy=average_accuracy,
            latency_ms=average_latency,
            cost_usd=cost_usd_per_case * len(golden_set),
        ),
        case_scores=case_scores,
    )


def run_regression(
    runner: Runner,
    *,
    golden_set: GoldenSet | None = None,
    prompt_version: str = "unknown",
    cost_usd_per_case: float = 0.0,
) -> RegressionResult:
    """Run and score a prompt version against the golden set."""

    return score_golden_set(
        golden_set or load_golden_set(),
        runner,
        prompt_version=prompt_version,
        cost_usd_per_case=cost_usd_per_case,
    )
