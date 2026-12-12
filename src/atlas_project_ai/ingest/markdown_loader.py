"""Load Markdown files into the unified corpus schema."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
from atlas_project_ai.ingest.schemas import CorpusRecord


def load_markdown(directory: str | Path) -> tuple[list[CorpusRecord], list[str]]:
    records: list[CorpusRecord] = []
    errors: list[str] = []
    folder = Path(directory)
    if not folder.exists():
        return [], [f"Markdown directory does not exist: {folder}"]
    if not folder.is_dir():
        return [], [f"Markdown path is not a directory: {folder}"]

    for path in sorted(folder.glob("*.md")):
        try:
            content = path.read_text(encoding="utf-8").strip()
            if not content:
                errors.append(f"{path.name}: empty Markdown file skipped")
                continue
            title = next(
                (
                    line.lstrip("#").strip()
                    for line in content.splitlines()
                    if line.startswith("#") and line.lstrip("#").strip()
                ),
                path.stem.replace("_", " ").replace("-", " ").title(),
            )
            created_at = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
            records.append(
                CorpusRecord(
                    id=f"md:{path.stem}",
                    record_type="document",
                    title=title,
                    content=content,
                    source=str(path),
                    created_at=created_at,
                    metadata={"file_name": path.name, "format": "markdown"},
                )
            )
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            errors.append(f"{path.name}: {exc}")
    return records, errors
