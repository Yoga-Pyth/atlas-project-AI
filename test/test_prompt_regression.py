"""Prompt-library golden-set regression tests."""

import json
from pathlib import Path

import pytest

from atlas.prompts import (
    CHAT_QA_PROMPT,
    EXTRACTION_PROMPT,
    PROMPT_LIBRARY,
    load_golden_set,
    run_regression,
)


def test_prompt_library_is_versioned_and_renderable():
    extraction = PROMPT_LIBRARY.get("ticket_extraction")
    system, user = extraction.render(ticket="Duplicate charge on invoice INV-1")

    assert extraction.version == "1.0.0"
    assert EXTRACTION_PROMPT is extraction
    assert "valid JSON" in system
    assert "INV-1" in user

    qa = PROMPT_LIBRARY.get("chat_qa")
    _, qa_user = qa.render(context="Refunds take five days.", question="When?")
    assert "Refunds take five days." in qa_user
    assert CHAT_QA_PROMPT.version == "1.0.0"


def test_golden_set_contains_extraction_and_qa_cases():
    golden_set = load_golden_set()

    tasks = {case.task for case in golden_set}
    assert tasks == {"extraction", "qa"}
    assert len(golden_set) >= 6
    assert len({case.id for case in golden_set}) == len(golden_set)


def test_golden_set_regression_meets_baseline():
    result = run_regression(
        lambda case: case.expected,
        golden_set=load_golden_set(),
        prompt_version=EXTRACTION_PROMPT.version,
    )

    assert result.metrics.accuracy >= 0.80
    assert result.metrics.latency_ms < 5000
    assert result.metrics.cost_usd <= 0.10


def test_golden_set_json_is_valid_repository_artifact():
    path = Path(__file__).parents[1] / "src" / "atlas" / "prompts" / "golden_set.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert len(data) == len(load_golden_set())


if __name__ == "__main__":
    raise SystemExit(pytest.main(["-q", __file__]))
