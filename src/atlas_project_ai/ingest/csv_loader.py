"""Load support tickets from a CSV export."""

import csv
from datetime import datetime, timezone
from pathlib import Path

from atlas_project_ai.ingest.schemas import CorpusRecord


def load_tickets(csv_path: str | Path) -> tuple[list[CorpusRecord], list[str]]:
    records: list[CorpusRecord] = []
    errors: list[str] = []
    path = Path(csv_path)
    if not path.exists():
        return [], [f"CSV file does not exist: {path}"]

    required = {"id", "title", "description"}
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            headers = set(reader.fieldnames or [])
            missing = required - headers
            if missing:
                return [], [
                    f"CSV missing required columns: {', '.join(sorted(missing))}"
                ]
            for line_number, row in enumerate(reader, start=2):
                try:
                    ticket_id = (row.get("id") or "").strip()
                    title = (row.get("title") or "").strip()
                    description = (row.get("description") or "").strip()
                    if not ticket_id or not title or not description:
                        raise ValueError("id, title and description are required")
                    raw_date = (row.get("created_at") or "").strip()
                    created_at = (
                        datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
                        if raw_date
                        else datetime.now(timezone.utc)
                    )
                    if created_at.tzinfo is None:
                        created_at = created_at.replace(tzinfo=timezone.utc)
                    records.append(
                        CorpusRecord(
                            id=f"ticket:{ticket_id}",
                            record_type="ticket",
                            title=title,
                            content=description,
                            source=str(path),
                            created_at=created_at,
                            metadata={
                                "status": (row.get("status") or "unknown").strip(),
                                "priority": (row.get("priority") or "normal").strip(),
                                "ticket_id": ticket_id,
                            },
                        )
                    )
                except (ValueError, TypeError) as exc:
                    errors.append(f"CSV line {line_number}: {exc}")
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        errors.append(f"Could not read CSV: {exc}")
    return records, errors
