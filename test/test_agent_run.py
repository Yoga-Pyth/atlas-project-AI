
from datetime import datetime, timedelta

import pytest

from atlas_project_ai.models import AgentRun


def test_create_agent_run():
    run = AgentRun(
        run_id="R001",
        agent_name="SupportAgent"
    )

    assert run.run_id == "R001"
    assert run.agent_name == "SupportAgent"


def test_agent_run_default_status():
    run = AgentRun("R001", "SupportAgent")

    assert run.status == "running"


def test_agent_run_invalid_id():
    with pytest.raises(ValueError):
        AgentRun("", "SupportAgent")


def test_agent_run_invalid_agent_name():
    with pytest.raises(ValueError):
        AgentRun("R001", "")


def test_agent_run_invalid_status():
    with pytest.raises(ValueError):
        AgentRun(
            "R001",
            "SupportAgent",
            status="unknown"
        )


def test_agent_run_valid_completed_status():
    run = AgentRun(
        "R001",
        "SupportAgent",
        status="completed"
    )

    assert run.status == "completed"


def test_agent_run_valid_failed_status():
    run = AgentRun(
        "R001",
        "SupportAgent",
        status="failed"
    )

    assert run.status == "failed"


def test_agent_run_finish_without_start():
    finish = datetime(2026, 12, 11, 10, 0)

    with pytest.raises(ValueError):
        AgentRun(
            "R001",
            "SupportAgent",
            finished_at=finish
        )


def test_agent_run_finish_before_start():
    start = datetime(2026, 12, 11, 10, 0)
    finish = start - timedelta(minutes=5)

    with pytest.raises(ValueError):
        AgentRun(
            "R001",
            "SupportAgent",
            started_at=start,
            finished_at=finish
        )


def test_agent_run_valid_timestamps():
    start = datetime(2026, 12, 11, 10, 0)
    finish = datetime(2026, 12, 11, 10, 30)

    run = AgentRun(
        "R001",
        "SupportAgent",
        status="completed",
        started_at=start,
        finished_at=finish
    )

    assert run.started_at == start
    assert run.finished_at == finish