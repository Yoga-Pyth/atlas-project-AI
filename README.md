# Atlas Copilot

Atlas Copilot is a FastAPI and React application for ingesting support
knowledge and generating structured ticket summaries through an AI chat panel.

## Requirements

- Python 3.13 or newer
- [uv](https://docs.astral.sh/uv/)
- Node.js 20 or newer and npm

## Install

From the repository root, install the Python project and frontend dependencies:

```powershell
uv sync
npm --prefix src/frontend install
```

## Run locally

Start the backend from the repository root:

```powershell
uv run dev
```

The API listens at `http://127.0.0.1:8000`. Interactive API documentation is
available at `http://127.0.0.1:8000/docs`.

In another terminal, start the frontend from the repository root:

```powershell
npm run dev
```

Open the URL Vite prints in the terminal. It normally uses
`http://localhost:5173`; if that port is in use, Vite may choose another
available port. The backend permits local Vite ports 5170–5179.

## Enable AI chat

Add your model provider credentials to the repository-root `.env` file:

```dotenv
LLM_API_KEY=your-provider-api-key
LLM_MODEL=gpt-4o-mini
LLM_BASE_URL=https://api.openai.com/v1
```

`LLM_API_KEY` is required for chat summarization. `LLM_MODEL` and
`LLM_BASE_URL` are optional; the values shown are the defaults. Restart the
backend after changing `.env`. Do not commit or share API keys.

`ATLAS_API_TOKEN` is reserved for authentication to an optional ingestion
source; it does not configure the AI chat provider.

The frontend API base URL defaults to `http://localhost:8000`. To override it,
set `VITE_API_BASE_URL` in the frontend environment and restart Vite.

If chat reports a network error, confirm `uv run dev` is running and that the
frontend is using the expected API base URL. If the API responds with HTTP 503,
confirm `LLM_API_KEY` is set in the repository-root `.env` and restart the
backend.

## Sample data

The repository includes sample knowledge documents in `data/markdown/`:

- `api_guide.md` — internal API troubleshooting and common checks.
- `python_basics.md` — Python variables and functions for support engineers.

Support tickets are provided by `data/tickets.csv`:

| ID | Title | Description | Status | Priority |
| --- | --- | --- | --- | --- |
| 1001 | Login failure | User cannot sign in after password reset | open | high |
| 1002 | Slow dashboard | Dashboard takes more than ten seconds to load | open | medium |
| 1003 | Missing report | Monthly report is not visible in downloads | closed | low |
| 1004 | *(missing)* | This row is intentionally malformed | open | low |

The CSV row for ticket `1004` is intentionally invalid because it has no title.
The loader reports and skips invalid rows while continuing to ingest valid
records. The combined normalized corpus is written to `data/corpus.json` by
the ingestion CLI. The API can also read records directly from its configured
sources.

## Ingestion

Run the ingestion pipeline and write its normalized corpus to
`data/corpus.json`:

```powershell
uv run atlas-ingest
```

The API also exposes `POST /ingest` and `GET /documents`. Configure input
locations and an optional API source with `ATLAS_MARKDOWN_DIR`,
`ATLAS_TICKETS_CSV`, `ATLAS_API_URL`, and `ATLAS_API_TOKEN`.

## Checks

Run Python tests and lint:

```powershell
uv run pytest
uv run ruff check src test
```

Run frontend tests, type-check, and build:

```powershell
npm test
npm run build
```

## Project structure

- `src/atlas_project_ai/` — FastAPI application, ingestion pipeline, and LLM
  integration.
- `src/frontend/` — React, TypeScript, Vite, chat UI, and frontend tests.
- `data/` — sample Markdown and CSV inputs, generated corpus, and telemetry.
- `test/` — Python test suite.