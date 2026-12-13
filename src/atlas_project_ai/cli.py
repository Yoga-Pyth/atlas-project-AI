"""Atlas Copilot command-line entry point."""

from atlas_project_ai.ingest.cli import main as ingest_main


def main() -> None:
    ingest_main()
