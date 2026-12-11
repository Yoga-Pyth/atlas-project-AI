
from dataclasses import dataclass
from datetime import datetime


@dataclass
class AgentRun:
    run_id: str
    agent_name: str
    status: str = "running"
    started_at: datetime | None = None
    finished_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.run_id.strip():
            raise ValueError("Run ID cannot be empty")

        if not self.agent_name.strip():
            raise ValueError("Agent name cannot be empty")

        if self.status not in {"running", "completed", "failed"}:
            raise ValueError("Invalid agent run status")

        if self.finished_at is not None and self.started_at is None:
            raise ValueError("Start time is required")

        if (
            self.finished_at is not None
            and self.started_at is not None
            and self.finished_at < self.started_at
        ):
            raise ValueError("Finish time cannot be before start time")