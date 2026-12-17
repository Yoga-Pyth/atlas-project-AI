# Atlas Copilot - Day 11

This project implements **Retrieval-Augmented Generation (RAG)** for the
Atlas Copilot corpus described in:



## What was implemented

- Chunked Atlas corpus records into meaningful passages with overlap.
- Embedded and stored chunks in a persistent local Chroma vector database.
- Added metadata filtering by `record_type` and `source`.
- Added a retrieve, augment, and generate flow.
- Added authenticated `POST /ask`.
- Required the model to use inline citation numbers such as `[1]`.
- Rejected invalid citations and returned the explicit no-answer response when
  the corpus did not contain enough evidence.
- Added source attribution with title, source path, record type, chunk index,
  and optional URL.
- Updated the React chat panel to render inline citations as clickable links.
- Added backend and frontend tests for chunking, filtering, citation validation,
  no-answer behavior, and source rendering.
- Added Chroma settings to `.env.example`, Compose, and the API.

## Project structure

```text
src/atlas_project_ai/rag.py
  Chunking, Chroma storage, retrieval, prompt augmentation, and citation checks

src/atlas_project_ai/api/main.py
  POST /ask endpoint and RAG lifecycle setup

src/atlas_project_ai/api/schemas.py
  AskRequest, AskResponse, and SourceCitation contracts

src/frontend/src/services/chatService.ts
  Calls POST /ask

src/frontend/src/components/ui/MessageBubble.tsx
  Renders clickable inline citations and source links

test/test_rag.py
  RAG backend tests
```

## Requirements

- Windows PowerShell
- Python 3.13 or newer
- [uv](https://docs.astral.sh/uv/)
- Node.js 22 and npm

## Configure `.env`

Create `.env` from the example:

```powershell
Copy-Item .env.example .env
```

Set a long, unique token:

```env
ATLAS_AUTH_TOKEN=replace-with-a-random-secret
```

For generated answers, set an LLM API key:

```env
LLM_API_KEY=your-api-key
LLM_MODEL=gpt-4o-mini
LLM_BASE_URL=https://api.openai.com/v1
```

Chroma settings:

```env
ATLAS_CHROMA_PATH=data/chroma
ATLAS_CHROMA_COLLECTION=atlas_corpus
```

If `LLM_API_KEY` is empty, `/ask` returns the no-answer response instead of
calling an LLM. Never commit `.env` or share its secret values.

The login page expects the **value** of `ATLAS_AUTH_TOKEN`, not the variable
name. For example, if `.env` contains:

```env
ATLAS_AUTH_TOKEN=my-secret-token
```

Enter `my-secret-token` in the browser login form.

## Install dependencies

From the repository root:

```powershell
uv sync
npm ci --prefix src/frontend
```

## Run the application

Start the API:

```powershell
uv run dev
```

Start the React frontend in another PowerShell terminal:

```powershell
npm run dev --prefix src/frontend
```

Open:

- Frontend: <http://localhost:5173>
- API docs: <http://127.0.0.1:8000/docs>
- API health: <http://127.0.0.1:8000/health>

The frontend uses `/api` and Vite proxies it to the API by default.

## Use `POST /ask`

Replace `YOUR_ATLAS_AUTH_TOKEN` with the value from `.env`:

```powershell
curl.exe -X POST http://127.0.0.1:8000/ask `
  -H "Content-Type: application/json" `
  -H "Authorization: Bearer YOUR_ATLAS_AUTH_TOKEN" `
  --data-raw '{"question":"What does the Atlas corpus say about remote work?"}'
```

Optional filters:

```json
{
  "question": "What does the Atlas corpus say about remote work?",
  "record_type": "document",
  "source": "data/markdown/policy.md"
}
```

The response contains:

```json
{
  "answer": "Remote work is allowed [1].",
  "found": true,
  "sources": [
    {
      "number": 1,
      "id": "document-id",
      "title": "Remote Work Policy",
      "source": "data/markdown/policy.md",
      "record_type": "document",
      "chunk_index": 0,
      "url": null
    }
  ]
}
```

When evidence is insufficient:

```json
{
  "answer": "I don't have enough information in the Atlas corpus to answer that question.",
  "found": false,
  "sources": []
}
```

## Run tests and checks

Backend tests:

```powershell
uv run pytest -q
```

Backend lint:

```powershell
uv run ruff check src test
```

Frontend tests, type-check, production build, and bundle check:

```powershell
npm run build --prefix src/frontend
```

Regenerate frontend API types after changing FastAPI contracts:

```powershell
npm run generate:api --prefix src/frontend
```

## Run with Docker Compose

```powershell
docker compose up --build -d
docker compose ps
```

Open <http://localhost:8080>. The named volume persists both the API telemetry
database and the local Chroma vector store.
