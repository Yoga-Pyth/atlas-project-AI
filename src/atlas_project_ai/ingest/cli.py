"""Command-line entry point for running the ingestion pipeline."""

import json
import os
from pathlib import Path

from dotenv import load_dotenv

from atlas_project_ai.ingest.pipeline import IngestionPipeline


def main() -> None:
    load_dotenv()
    pipeline = IngestionPipeline(
        markdown_dir=os.getenv("ATLAS_MARKDOWN_DIR", "data/markdown"),
        csv_path=os.getenv("ATLAS_TICKETS_CSV", "data/tickets.csv"),
        api_url=os.getenv("ATLAS_API_URL") or None,
        api_token=os.getenv("ATLAS_API_TOKEN") or None,
        timeout=float(os.getenv("ATLAS_API_TIMEOUT", "10")),
        max_retries=int(os.getenv("ATLAS_API_MAX_RETRIES", "3")),
    )
    result = pipeline.run()
    output = Path(os.getenv("ATLAS_OUTPUT_FILE", "data/corpus.json"))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            [record.model_dump(mode="json") for record in result.records], indent=2
        ),
        encoding="utf-8",
    )
    print(f"Records loaded: {len(result.records)}")
    print(f"Quality passed: {result.quality.passed}")
    print(f"Source counts: {result.quality.source_counts}")
    print(f"Errors/skipped records: {len(result.errors)}")
    for error in result.errors:
        print(f"- {error}")
    print(f"Corpus saved to: {output}")


if __name__ == "__main__":
    main()
