# Atlas Copilot

Atlas Copilot is a full-stack support and knowledge assistant. The application
uses a FastAPI backend and a React/TypeScript client, with a token-authenticated
UI, typed API contracts generated from FastAPI's OpenAPI schema, cached API
queries, and a live SSE chat experience.

## Features

- React Router pages for the dashboard, tickets, documents, and assistant.
  Protected pages require a valid bearer token; page bundles are loaded lazily.
- FastAPI endpoints for health, authentication, documents, ingestion,
  summarization, and streamed chat.
- TypeScript API types generated from the FastAPI OpenAPI schema and an
  `openapi-fetch` client for JSON API requests.
- TanStack Query for health-query caching, retry behavior, and invalidation.
- Server-Sent Events (SSE) render assistant tokens as they arrive. The chat
  includes Stop, Retry, an accessible status/live region, first-token latency,
  and separate client, service, and network error messages. If a stream fails
  after producing text, the partial answer remains visible.
- Docker Compose deployment serving the React app through Nginx alongside the
  FastAPI service. Nginx proxies API calls and disables buffering for SSE.

## Requirements

- Python 3.13 or newer and [uv](https://docs.astral.sh/uv/)
- Node.js 22 and npm
- Docker Desktop with its Linux engine, if running with Compose
- An LLM provider API key for actual assistant answers (optional for startup)

## Configuration

Create a root `.env` file and set a long, unique `ATLAS_AUTH_TOKEN`. The
`.env.example` file lists the supported settings:

```powershell
Copy-Item .env.example .env
notepad .env
```

Replace the placeholder token before starting the application. Do not commit
`.env` or share its values. The current authentication setup uses one
environment-configured shared token, not individual accounts or roles. Enter
only the token value on the login page.

Set `LLM_API_KEY` in `.env` to enable chat and summarization. Without it, the
API and UI can still start, but those AI requests return HTTP 503. `LLM_MODEL`
and `LLM_BASE_URL` are optional; defaults are `gpt-4o-mini` and
`https://api.openai.com/v1`.

## Run locally

From the repository root, install the locked Python dependencies:

```powershell
uv sync
```

Start the API in one PowerShell terminal:

```powershell
uv run dev
```

Install the frontend dependencies and start Vite in a second terminal:

```powershell
npm ci --prefix src/frontend
npm run dev --prefix src/frontend
```

Open <http://localhost:5173>. The API is available at
<http://127.0.0.1:8000>, and its interactive docs are at
<http://127.0.0.1:8000/docs>.

Vite proxies `/api` to `http://127.0.0.1:8000` by default. To use a different
backend for the dev proxy, set `ATLAS_API_PROXY_TARGET` in the frontend's Vite
environment. For a direct browser-to-API connection, set
`VITE_API_BASE_URL` and configure `ATLAS_CORS_ORIGINS` on the API as a
comma-separated list of allowed origins. The API's default CORS settings allow
the local Vite development ports.

## Run with Docker Compose

Make sure Docker Desktop's Linux engine is running and that root `.env` has a
non-empty `ATLAS_AUTH_TOKEN`. Then, from the repository root, build and start
the app:

```powershell
docker compose up --build -d
docker compose ps
```

Open <http://localhost:8080> and sign in with the token from `.env`. Set
`ATLAS_WEB_PORT` in `.env` to change the host port. To inspect logs or stop the
stack:

```powershell
docker compose logs -f api web
docker compose down
```

Compose waits for the API health check before starting the web service. The
API is exposed to the web container on the Compose network; the browser reaches
it through Nginx at `/api/`. A named volume persists the API telemetry database.

## API and streaming

The main endpoints are:

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Public API health check |
| `POST` | `/auth/validate` | Validate the configured bearer token |
| `GET` | `/documents` | List documents (authentication required) |
| `POST` | `/ingest` | Run or reuse ingestion (authentication required) |
| `POST` | `/summarize` | Summarize text (authentication required) |
| `POST` | `/chat/stream` | Stream chat response as SSE (authentication required) |

`POST /chat/stream` sends `token` events while generating, then a `done` event.
If generation fails, it sends an `error` event; the UI retains any partial
answer and offers Retry. Pressing Stop aborts the client request, and
cancellation propagates through the server's async stream.

To try the streaming endpoint from PowerShell, replace the placeholder with
the token configured in `.env`:

```powershell
curl.exe -N -X POST http://127.0.0.1:8000/chat/stream `
  -H "Content-Type: application/json" `
  -H "Accept: text/event-stream" `
  -H "Authorization: Bearer YOUR_ATLAS_AUTH_TOKEN" `
  --data-raw '{"text":"A valid ticket description to test streaming."}'
```

Look for `event: token` entries followed by `event: done`. In the UI, send a
longer prompt and confirm text appears before generation completes; try Stop
while it is responding to verify the partial answer is kept.

### Regenerate the typed API schema

The checked-in TypeScript definitions are generated from FastAPI's
`/openapi.json`. With the API running, regenerate them after changing API
contracts:

```powershell
npm run generate:api --prefix src/frontend
```

## Ingestion

Sample inputs are in `data/markdown/` and `data/tickets.csv`. Run the ingestion
command with:

```powershell
uv run atlas-ingest
```

The ingestion pipeline validates records and writes the normalized corpus to
`data/corpus.json`. Optional source settings include `ATLAS_MARKDOWN_DIR`,
`ATLAS_TICKETS_CSV`, `ATLAS_API_URL`, and `ATLAS_API_TOKEN`.

## Tests and quality checks

Run backend tests and lint:

```powershell
uv run pytest -q
uv run ruff check src test
```

Run frontend tests, coverage, type-checking, production build, and the bundle
budget check:

```powershell
npm run build --prefix src/frontend
```

The frontend test suite includes route/auth, streamed response, and
accessibility checks. The build enforces minimum coverage thresholds of 80%
for statements, lines, and functions and 70% for branches. The production
JavaScript budget is 100 KiB gzip per chunk and 150 KiB gzip total.

## Prompt library and regression checks

The versioned Atlas prompt assets live in `atlas.prompts` (with a
`atlas_project_ai.prompts` compatibility import):

- `src/atlas/prompts/library.py` defines versioned extraction and chat prompt
  templates.
- `src/atlas/prompts/golden_set.json` contains extraction and Q&A regression
  cases.
- `scripts/run_prompt_regression.py` reports accuracy, latency, and cost for a
  prompt version.

The golden-set regression runs in the normal pytest suite. Run it directly
with:

```powershell
uv run python scripts/run_prompt_regression.py --json
```

A prompt change should update the prompt version and golden-set thresholds,
run the regression, and record the result before the change is accepted.