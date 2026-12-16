# Atlas Copilot

Atlas Copilot is an enterprise support and knowledge copilot built with Python, FastAPI, React, TypeScript, Vite, and Tailwind CSS. It ingests support data and provides a web client for dashboards and AI-assisted ticket summaries.

## Day 6 Project Details

The Day 6 implementation creates the complete reusable frontend foundation.

### Completed Features

- Vite, React, and TypeScript application
- Responsive application layout with sidebar and workspace header
- Design tokens for colours, spacing, typography, borders, and radius
- Tailwind CSS integration
- Typed reusable components:
  - Button
  - Badge
  - Card
  - Message Bubble
  - Skeleton
  - Toast
  - Modal
  - Empty State
- Dashboard with tickets, documents, AI assistant, and summary results
- FastAPI integration through the `/summarize` endpoint
- CORS configuration for local frontend origins
- Local fallback summarizer when no external LLM key is configured
- Vitest and Testing Library component tests
- Production build configuration

The frontend source is in `src/frontend`. The Python API is in `src/atlas_project_ai/api`.

## Requirements

- Python 3.13 or later
- Node.js 18 or later
- `uv`
- npm

## Environment Setup

Create the project-root `.env` file:

```powershell
New-Item -Path .env -ItemType File -Force
```

Example backend configuration:

```env
ATLAS_MARKDOWN_DIR=data/markdown
ATLAS_TICKETS_CSV=data/tickets.csv
ATLAS_OUTPUT_FILE=data/corpus.json
ATLAS_API_MAX_CONCURRENCY=2
ATLAS_SERVICE_MAX_ATTEMPTS=2
ATLAS_SERVICE_RETRY_DELAY=0.5
ATLAS_API_TIMEOUT=10
ATLAS_API_MAX_RETRIES=3

LLM_API_KEY=
LLM_MODEL=gpt-4o-mini
LLM_BASE_URL=https://api.openai.com/v1
LLM_TIMEOUT_SECONDS=20
```

Create the frontend environment file:

```env
# src/frontend/.env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

Do not put API keys in `src/frontend/.env`. Keep secret keys in the project-root `.env` and rotate keys that may have been exposed.

## Install Dependencies

From the project root:

```powershell
uv sync

cd src/frontend
npm ci
```

## Run the Backend

From the project root:

```powershell
uv run uvicorn atlas_project_ai.api.main:app --host 127.0.0.1 --port 8000
```

Backend URLs:

- API: <http://127.0.0.1:8000>
- Health check: <http://127.0.0.1:8000/health>
- API documentation: <http://127.0.0.1:8000/docs>
- Summarize endpoint: `POST http://127.0.0.1:8000/summarize`

## Run the Frontend

From `src/frontend`:

```powershell
cd src/frontend
npm run dev
```

Frontend URL:

- <http://127.0.0.1:5173>

Keep both the backend and frontend servers running in separate terminals.

## Build the Frontend

```powershell
cd src/frontend
npm run build
```

Preview the production build:

```powershell
npm run preview -- --host 127.0.0.1 --port 4173
```

## Tests

Run frontend component tests:

```powershell
cd src/frontend
npm test
```

Run backend tests:

```powershell
uv run pytest -q
```

Run focused LLM/API tests:

```powershell
uv run pytest test/test_api_endpoints.py test/test_llm_schemas.py test/test_llm_service.py -q
```

## Port 8000 Already in Use

Stop the process currently listening on port 8000:

```powershell
Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue |
  Select-Object -ExpandProperty OwningProcess -Unique |
  ForEach-Object { Stop-Process -Id $_ -Force }
```

Then start the backend again:

```powershell
uv run uvicorn atlas_project_ai.api.main:app --host 127.0.0.1 --port 8000
```
