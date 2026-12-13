# Atlas Project AI

Atlas Project AI ingests Markdown documents, support tickets, and optional API records into a normalized corpus. It also provides a FastAPI service for triggering ingestion and browsing records.

## Requirements

- Python 3.13 or later
- [uv](https://docs.astral.sh/uv/)

## Quick Start

Run these commands from the repository root in PowerShell or another terminal:

```powershell
uv sync
uv run atlas --version
uv run atlas-ingest
```

The ingest command reads Markdown files from `data/markdown` and tickets from `data/tickets.csv` by default. It writes the normalized corpus to `data/corpus.json` and reports any skipped or invalid records.

## Run the API

Start the development server:

```powershell
uv run uvicorn atlas_project_ai.api.main:app --reload
```

Keep that terminal open, then visit:

- `http://127.0.0.1:8000/docs` to try the API interactively
- `http://127.0.0.1:8000/health` to check that the service is running

The API provides `POST /ingest` to load the corpus and `GET /documents` to browse records. Use `/docs` to see request fields and try these endpoints. Stop the server with `Ctrl+C`.

## Docker

Make sure Docker Desktop is running and its Linux engine is ready. You can check the daemon connection with:

```powershell
docker info
```

From the repository root, build the image with:

```powershell
docker build -t atlas-copilot:day4 .
```

This build command requires a `Dockerfile` in the repository root. Add one before building; there is not currently a `Dockerfile` in this repository.

## Optional Configuration

The ingestion command loads settings from environment variables or a `.env` file in the repository root:

| Variable | Default | Purpose |
|---|---|---|
| `ATLAS_MARKDOWN_DIR` | `data/markdown` | Markdown input directory |
| `ATLAS_TICKETS_CSV` | `data/tickets.csv` | Ticket CSV input file |
| `ATLAS_OUTPUT_FILE` | `data/corpus.json` | Output corpus path |
| `ATLAS_API_URL` | unset | Optional API record source |
| `ATLAS_API_TOKEN` | unset | Optional token for the API source |
| `ATLAS_API_TIMEOUT` | `10` | API request timeout in seconds |
| `ATLAS_API_MAX_RETRIES` | `3` | Maximum API source retries |

Example `.env`:

```dotenv
ATLAS_MARKDOWN_DIR=data/markdown
ATLAS_TICKETS_CSV=data/tickets.csv
ATLAS_OUTPUT_FILE=data/corpus.json
```

Do not commit real API tokens or other secrets.

## Development Commands

Run from the repository root:

| Command | Purpose |
|---|---|
| `uv sync` | Install and synchronize project dependencies |
| `uv run atlas --version` | Check the Atlas CLI |
| `uv run atlas-ingest` | Run the ingestion pipeline |
| `uv run pytest` | Run the test suite |
| `uv run pytest --cov=atlas_project_ai --cov-report=term-missing` | Run tests and show coverage |
| `uv run ruff check .` | Check code quality |
| `uv run ruff format .` | Format Python files |

The package import path is `atlas_project_ai`; for example, use `uv run uvicorn atlas_project_ai.api.main:app --reload` to run the API.
