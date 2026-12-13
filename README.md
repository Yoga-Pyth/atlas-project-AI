# Atlas Copilot

Atlas Copilot is a FastAPI and React application for support knowledge
ingestion and AI-assisted ticket responses. The Day 8 full-stack flow uses
generated OpenAPI types, a same-origin development proxy, and server-sent
events (SSE) to stream chat responses into the UI.

## Requirements

- Python 3.13 or newer and [uv](https://docs.astral.sh/uv/)
- Node.js 20 or newer and npm

## Install

Run these commands from the repository root:

```powershell
uv sync
npm --prefix src/frontend install
```

## Run locally

Start the API in one terminal:

```powershell
uv run dev
```

Start the frontend in a second terminal:

```powershell
npm run dev
```

Open the Vite URL, normally `http://localhost:5173`. The API listens at
`http://127.0.0.1:8000`; its interactive docs are at
`http://127.0.0.1:8000/docs`.

## Configure

Add model settings to the repository-root `.env` file to enable AI responses:

```dotenv
LLM_API_KEY=your-provider-api-key
LLM_MODEL=gpt-4o-mini
LLM_BASE_URL=https://api.openai.com/v1
```

`LLM_API_KEY` is required for chat and summarization. The other values are
optional. Without a key, the API still starts, but chat returns HTTP 503. Keep
credentials private and restart the API after changing `.env`.

In development, Vite proxies `/api` to `http://127.0.0.1:8000`. Set
`ATLAS_API_PROXY_TARGET` in the frontend environment to use another backend.
For a direct frontend-to-API connection, set `VITE_API_BASE_URL` and configure
`ATLAS_CORS_ORIGINS` on the API as a comma-separated list of allowed origins.

Optional ingestion settings are `ATLAS_MARKDOWN_DIR`, `ATLAS_TICKETS_CSV`,
`ATLAS_API_URL`, and `ATLAS_API_TOKEN`. The API token is only for an optional
ingestion source; it does not configure the LLM.

## Day 8 chat flow

- `POST /chat/stream` sends validated chat input and returns SSE `token`, `done`,
  and `error` events. The React panel renders tokens as they arrive.
- Stop, Clear, and navigating away abort the client request. The server
  propagates cancellation to the provider stream. If a stream fails, received
  text remains visible and the UI offers a retry.
- The status line reports time to first token in milliseconds. Client errors,
  service errors, and network failures have distinct messages; unexpected UI
  render errors are caught by a recoverable error boundary.
- TanStack Query caches API health for 30 seconds, retries eligible failures,
  and refreshes the health query after a chat failure. Chat responses are not
  cached.
- The JSON API client is typed from FastAPI's OpenAPI schema. With the API
  running, regenerate `src/frontend/src/types/api.ts` after contract changes:

```powershell
npm run generate:api --prefix src/frontend
```

Other API routes include `GET /health`, `POST /summarize`, `POST /ingest`, and
`GET /documents`.

## Ingestion and data

Run the ingestion pipeline with:

```powershell
uv run atlas-ingest
```

Sample Markdown and ticket data are in `data/markdown/` and `data/tickets.csv`.
The ingestion pipeline validates records and writes the normalized corpus to
`data/corpus.json`.

## Verify

Run the complete backend tests and lint checks:

```powershell
uv run pytest -q
uv run ruff check src test
```

Run the complete frontend tests and production type-check/build:

```powershell
npm test --prefix src/frontend
npm run build --prefix src/frontend
```

Focused streaming checks:

```powershell
uv run pytest test/test_api_endpoints.py -q
uv run pytest test/test_llm_service.py::test_openai_provider_streams_content_deltas -q
npm test --prefix src/frontend -- --run src/test/ChatPanel.test.tsx src/test/UI.test.tsx
```

## Day 8 success criteria

The integration is ready when `/health` responds successfully, the frontend
uses the generated API types, and a configured LLM response streams into chat
token by token. Stop should cancel generation; a failed stream should preserve
partial text and allow retry. The status line should show first-token latency.

## Project layout

- `src/atlas_project_ai/` — FastAPI routes, ingestion, and LLM services.
- `src/frontend/` — React UI, generated API types, and frontend tests.
- `data/` — sample Markdown, CSV, corpus, and telemetry data.
- `test/` — Python test suite.