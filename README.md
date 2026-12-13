# Atlas Copilot

Atlas Copilot is a FastAPI and React application for support knowledge
ingestion and AI-assisted ticket responses. Day 9 adds a real-time streaming
chat experience: FastAPI sends server-sent events (SSE), and the React panel
renders the response as it arrives.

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

Start the API in one PowerShell terminal:

```powershell
uv run dev
```

Start the frontend in a second terminal:

```powershell
npm run dev --prefix src/frontend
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

## Day 9 streaming chat

- `POST /chat/stream` accepts validated chat input and responds as
  `text/event-stream`. It sends `token` events as text is generated, followed
  by `done` when generation completes. A failure is sent as an `error` event.
- The React chat panel renders tokens incrementally. Its status line reports
  the time to first token and the current/completed state.
- **Stop**, **Clear**, or navigating away aborts the client request; cancellation
  propagates to the provider stream. **Retry** resends the last prompt.
- If a stream fails after returning text, the partial answer remains visible
  and the UI offers a retry. Client, service, and network errors are shown
  distinctly.
- Chat updates are announced through accessible live/status regions. The
  health endpoint is cached by TanStack Query; chat responses are not cached.

You can test the SSE endpoint directly from PowerShell with `curl.exe`:

```powershell
curl.exe -N -X POST http://127.0.0.1:8000/chat/stream `
  -H "Content-Type: application/json" `
  -H "Accept: text/event-stream" `
  --data-raw '{"text":"A valid ticket description to test streaming."}'
```

In the response, look for one or more `event: token` entries followed by
`event: done`. In the UI, send a longer prompt and confirm text appears
incrementally; try **Stop** while it is responding to check that the partial
answer is retained.

The JSON API client is typed from FastAPI's OpenAPI schema. With the API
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

Run the backend tests and lint checks:

```powershell
uv run pytest -q
uv run ruff check src test
```

Run the frontend tests and production type-check/build:

```powershell
npm test --prefix src/frontend
npm run build --prefix src/frontend
```

Focused Day 9 streaming checks:

```powershell
uv run pytest test/test_api_endpoints.py -q
uv run pytest test/test_llm_service.py::test_openai_provider_streams_content_deltas -q
npm test --prefix src/frontend -- --run src/test/ChatPanel.test.tsx src/test/useChat.test.tsx src/test/chatService.test.ts
```

## Day 9 success criteria

The Day 9 flow is ready when a configured LLM response streams token by token
from FastAPI into the chat panel. Stop should cancel generation while retaining
received text; failures should preserve partial text and allow retry. The
status line should show first-token latency, and incoming chat updates should
be accessible to assistive technology.

## Project layout

- `src/atlas_project_ai/` — FastAPI routes, ingestion, and LLM services.
- `src/frontend/` — React UI, generated API types, and frontend tests.
- `data/` — sample Markdown, CSV, corpus, and telemetry data.
- `test/` — Python test suite.