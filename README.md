# Atlas Project AI

Atlas Project AI ingests Markdown documents and support tickets into a normalized corpus. It also provides a FastAPI service for ingestion and browsing records, plus LLM summarization components.

## Requirements

- Python 3.13 or later
- `uv`
- Docker Desktop only if building a container image

## Setup and Ingestion

Run these commands from the repository root:

```powershell
uv sync
uv run atlas --version
uv run atlas-ingest
```

By default, ingestion reads Markdown files from `data/markdown` and tickets from `data/tickets.csv`, then writes `data/corpus.json`. The command reports records loaded, quality status, and skipped or invalid records.

## Run the API

Start the development server:

```powershell
uv run uvicorn atlas_project_ai.api.main:app --reload
```

While it is running, open:

- `http://127.0.0.1:8000/docs` for interactive API documentation
- `http://127.0.0.1:8000/health` for the health check

The API includes `POST /ingest` and `GET /documents`. Use `/docs` to inspect request fields and try the endpoints. Stop the server with `Ctrl+C`.

## Tests and Code Quality

```powershell
uv run pytest
uv run pytest --cov=atlas_project_ai --cov-report=term-missing
uv run ruff check .
uv run ruff format .
```

`ruff format .` applies formatting changes to Python files.

## Docker

Start Docker Desktop and wait for its Linux engine to be ready. Check the daemon connection:

```powershell
docker info
```

Build the image from the repository root:

```powershell
docker build -t atlas-copilot:day4 .
```

The build requires a `Dockerfile` in the repository root. There is currently no `Dockerfile` in this repository, so add one before running the build command.

## Configuration

The ingestion command loads optional values from a `.env` file in the repository root or from environment variables:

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

## Command Notes

- Use `uv run atlas-ingest` for ingestion. `uv run atlas_project_ai-ingest` is not a registered command.
- Use `uv run uvicorn atlas_project_ai.api.main:app --reload` to run the API. The old `atlas.api.main:app` path does not match this project's package name.
- If `docker info` cannot connect to the Docker API, start Docker Desktop and wait for the engine before building.
- To add a project dependency, use `uv add <package-name>`; `uv sync` installs dependencies already declared in the project configuration.
