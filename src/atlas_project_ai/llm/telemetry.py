
"""SQLite telemetry storage for LLM requests."""

import sqlite3
from pathlib import Path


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