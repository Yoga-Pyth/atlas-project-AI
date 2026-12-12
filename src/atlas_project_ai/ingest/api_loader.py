"""Fetch paginated records from a REST API with bounded retries."""

import time
from datetime import datetime, timezone
from typing import Any
import httpx
from pydantic import ValidationError
from atlas_project_ai.ingest.schemas import CorpusRecord


def _to_record(item: dict[str, Any], source_url: str) -> CorpusRecord:
    raw_date = item.get("created_at") or item.get("updated_at")
    created_at = (
        datetime.fromisoformat(str(raw_date).replace("Z", "+00:00"))
        if raw_date
        else datetime.now(timezone.utc)
    )
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return CorpusRecord(
        id=f"api:{item.get('id', '')}",
        record_type="api_record",
        title=str(item.get("title") or item.get("name") or ""),
        content=str(item.get("content") or item.get("description") or ""),
        source=source_url,
        created_at=created_at,
        metadata={
            k: v
            for k, v in item.items()
            if k not in {"id", "title", "name", "content", "description", "created_at"}
        },
    )


def load_api_records(
    base_url: str,
    token: str | None = None,
    timeout: float = 10.0,
    max_retries: int = 3,
    backoff_factor: float = 0.5,
    max_pages: int = 100,
) -> tuple[list[CorpusRecord], list[str]]:
    """Expected page format: {'results': [...], 'next': 'URL or null'}.

    Also accepts {'data': [...], 'next': ...}. A failed page is reported and
    stops pagination; records from earlier complete pages are retained.
    """
    records: list[CorpusRecord] = []
    errors: list[str] = []
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    next_url: str | None = base_url
    seen: set[str] = set()

    with httpx.Client(
        timeout=timeout, headers=headers, follow_redirects=True
    ) as client:
        for page in range(1, max_pages + 1):
            if not next_url:
                break
            if next_url in seen:
                errors.append(f"Pagination loop detected at {next_url}")
                break
            seen.add(next_url)
            response: httpx.Response | None = None
            for attempt in range(max_retries + 1):
                try:
                    response = client.get(next_url)
                    if response.status_code == 429 or response.status_code >= 500:
                        if attempt < max_retries:
                            retry_after = response.headers.get("Retry-After")
                            delay = (
                                float(retry_after)
                                if retry_after and retry_after.isdigit()
                                else backoff_factor * (2**attempt)
                            )
                            time.sleep(min(delay, 30.0))
                            continue
                    response.raise_for_status()
                    break
                except (
                    httpx.TimeoutException,
                    httpx.TransportError,
                    httpx.HTTPStatusError,
                ) as exc:
                    if (
                        isinstance(exc, httpx.HTTPStatusError)
                        and exc.response.status_code < 500
                        and exc.response.status_code != 429
                    ):
                        errors.append(f"API page {page} failed: {exc}")
                        response = None
                        break
                    if attempt == max_retries:
                        errors.append(f"API page {page} failed after retries: {exc}")
                        response = None
                        break
                    time.sleep(min(backoff_factor * (2**attempt), 30.0))
            if response is None:
                break
            try:
                payload = response.json()
                items = payload.get("results", payload.get("data"))
                if not isinstance(items, list):
                    raise ValueError("response must contain a 'results' or 'data' list")
            except (ValueError, TypeError) as exc:
                errors.append(f"API page {page} returned invalid JSON/data: {exc}")
                break

            for index, item in enumerate(items):
                try:
                    if not isinstance(item, dict):
                        raise ValueError("record must be a JSON object")
                    records.append(_to_record(item, base_url))
                except (ValidationError, ValueError, TypeError) as exc:
                    errors.append(f"API page {page}, record {index}: {exc}")

            next_value = payload.get("next")
            if next_value is None or next_value == "":
                next_url = None
            elif isinstance(next_value, str):
                next_url = str(httpx.URL(base_url).join(next_value))
            else:
                errors.append(f"API page {page}: 'next' must be a URL string or null")
                break
        else:
            errors.append(f"Stopped after reaching max_pages={max_pages}")
    return records, errors
