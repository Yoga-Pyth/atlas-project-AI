"""SQLite telemetry storage for LLM requests."""

import sqlite3
from math import ceil
from pathlib import Path
from typing import Any


class TelemetryStore:
    """Store LLM usage and cost information."""

    def __init__(
        self,
        database_path: str = "data/llm_telemetry.db",
    ) -> None:

        self.database_path = database_path

        Path(database_path).parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.create_table()

    def create_table(self) -> None:
        """Create telemetry table if it does not exist."""

        with sqlite3.connect(self.database_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS llm_requests (

                    request_id TEXT PRIMARY KEY,

                    ticket_id TEXT,

                    model TEXT,

                    prompt_tokens INTEGER NOT NULL,

                    completion_tokens INTEGER NOT NULL,

                    total_tokens INTEGER NOT NULL,

                    cost_usd REAL NOT NULL,

                    status TEXT NOT NULL,

                    attempts INTEGER NOT NULL,

                    error TEXT,

                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS agent_runs (
                    run_id TEXT PRIMARY KEY,
                    latency_ms REAL NOT NULL CHECK (latency_ms >= 0),
                    prompt_tokens INTEGER NOT NULL CHECK (prompt_tokens >= 0),
                    completion_tokens INTEGER NOT NULL CHECK (completion_tokens >= 0),
                    total_tokens INTEGER NOT NULL CHECK (total_tokens >= 0),
                    cost_usd REAL NOT NULL CHECK (cost_usd >= 0),
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS agent_runs_created_at "
                "ON agent_runs (created_at)"
            )

    def record(
        self,
        *,
        request_id: str,
        ticket_id: str | None,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: float,
        status: str,
        attempts: int,
        error: str | None = None,
    ) -> None:
        """Save one LLM request record."""

        with sqlite3.connect(self.database_path) as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO llm_requests (

                    request_id,
                    ticket_id,
                    model,
                    prompt_tokens,
                    completion_tokens,
                    total_tokens,
                    cost_usd,
                    status,
                    attempts,
                    error

                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    request_id,
                    ticket_id,
                    model,
                    prompt_tokens,
                    completion_tokens,
                    prompt_tokens + completion_tokens,
                    cost_usd,
                    status,
                    attempts,
                    error,
                ),
            )

    def record_agent_run(
        self,
        *,
        run_id: str,
        latency_ms: float,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: float,
        status: str,
    ) -> None:
        """Persist aggregate run metrics without storing prompts or responses."""
        with sqlite3.connect(self.database_path) as connection:
            connection.execute(
                """
                INSERT INTO agent_runs (
                    run_id,
                    latency_ms,
                    prompt_tokens,
                    completion_tokens,
                    total_tokens,
                    cost_usd,
                    status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    latency_ms,
                    prompt_tokens,
                    completion_tokens,
                    prompt_tokens + completion_tokens,
                    cost_usd,
                    status,
                ),
            )

    def agent_metrics(self, *, window_hours: int = 24) -> dict[str, Any]:
        """Aggregate recent run latency, usage, cost, and terminal statuses."""
        if window_hours < 1 or window_hours > 720:
            raise ValueError("window_hours must be between 1 and 720")
        with sqlite3.connect(self.database_path) as connection:
            rows = connection.execute(
                """
                SELECT latency_ms, prompt_tokens, completion_tokens,
                       total_tokens, cost_usd, status
                FROM agent_runs
                WHERE created_at >= datetime('now', ?)
                ORDER BY latency_ms
                """,
                (f"-{window_hours} hours",),
            ).fetchall()
        count = len(rows)
        latencies = [float(row[0]) for row in rows]
        statuses: dict[str, int] = {}
        for row in rows:
            run_status = str(row[5])
            statuses[run_status] = statuses.get(run_status, 0) + 1
        p95_index = max(0, ceil(0.95 * count) - 1) if count else 0
        return {
            "window_hours": window_hours,
            "run_count": count,
            "average_latency_ms": (
                round(sum(latencies) / count, 2) if count else 0.0
            ),
            "p95_latency_ms": round(latencies[p95_index], 2) if count else 0.0,
            "prompt_tokens": sum(int(row[1]) for row in rows),
            "completion_tokens": sum(int(row[2]) for row in rows),
            "total_tokens": sum(int(row[3]) for row in rows),
            "cost_usd": round(sum(float(row[4]) for row in rows), 8),
            "statuses": statuses,
        }
