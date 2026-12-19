# Atlas Copilot

Atlas Copilot is an authenticated RAG application for support documents,
tickets, and API records.

## Day 13: LCEL, memory, streaming, and tracing

Atlas Copilot now uses LangChain Core LCEL runnables for the RAG pipeline:

- A retriever runnable applies hybrid search, reranking, ACL filters, and query
  rewriting.
- A prompt runnable supplies grounded context, the question, and bounded
  conversation history.
- A model runnable invokes the configured LLM.
- A parser runnable converts model output to a string.
- A request-level LangSmith trace groups retrieval, rewrite, prompt, model,
  parser, and response steps under one root run.

Conversation memory is bounded to the latest six turns per conversation ID.
Only questions and successful grounded answers are stored. Retrieved context,
citations, and older turns are not retained.

The React UI consumes `POST /ask/stream` as server-sent events. Token events
update the assistant message while a final `done` event supplies the grounded
answer and citations.

### LangSmith configuration

Set the following values in `.env`:

```env
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your-langsmith-api-key
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
LANGSMITH_AGENT_ID=atlas-project-ai
LANGSMITH_AGENT_ENVIRONMENT=local
```

The API enables tracing only when `LANGSMITH_API_KEY` is configured. Agent
traces are addressed to `atlas-project-ai` in the `local` environment. Never
commit `.env` or share the key.

### Run Day 13

Install or refresh Python dependencies:

```powershell
uv sync
```

Start the API:

```powershell
uv run dev
```

Start the frontend:

```powershell
npm run dev --prefix src/frontend
```

Run the RAG evaluation:

```powershell
uv run atlas-rag-evaluation
```

The evaluation report remains at [evaluation/report.md](evaluation/report.md).

## Day 12: RAG v2 and evaluation


- Hybrid retrieval combines vector similarity with lexical ranking using
  reciprocal rank fusion.
- Reranking reorders retrieved chunks by query-term overlap and vector score.
- Query rewriting turns a user question into a concise retrieval query.
- Retrieval filters enforce `record_type`, `source`, and an optional
  `allowed_record_ids` allowlist before context is generated.
- A repeatable evaluation set measures the v1 baseline and each upgrade.
- An evaluation report records the measured lift from RAG v1 to RAG v2.

### Current measured results

The committed report at
[evaluation/report.md](evaluation/report.md) contains the latest run.

| Version | Faithfulness | Context precision | Context recall | Answer relevance |
| --- | ---: | ---: | ---: | ---: |
| v1 | 0.858 | 0.528 | 0.667 | 0.226 |
| hybrid | 0.885 | 0.764 | 1.000 | 0.280 |
| rerank | 0.885 | 0.917 | 1.000 | 0.280 |
| v2 | 0.880 | 1.000 | 1.000 | 0.421 |

RAG v2 lift over v1:

| Metric | v1 | v2 | Lift |
| --- | ---: | ---: | ---: |
| Faithfulness | 0.858 | 0.880 | +0.022 |
| Context precision | 0.528 | 1.000 | +0.472 |
| Context recall | 0.667 | 1.000 | +0.333 |
| Answer relevance | 0.226 | 0.421 | +0.195 |

The metrics are deterministic local heuristics:

- Context precision uses average precision over expected record chunks.
- Context recall checks whether any expected record appears in the retrieved
  context.
- Faithfulness measures answer-to-context token overlap.
- Answer relevance measures answer-to-reference token overlap.

The weakest v1 metric is answer relevance. The report also shows context recall
was the primary retrieval weakness, which is why hybrid retrieval is measured
before reranking and query rewriting.

## Evaluation set

[evaluation/eval_set.json](evaluation/eval_set.json) contains six cases that
cover:

- API troubleshooting questions
- Python concept questions
- Login failure tickets
- Slow dashboard tickets
- Missing report tickets

Each case contains:

- A natural-language question
- A reference answer
- Expected record IDs
- A known-good rewritten retrieval query

## Run the evaluation

From the repository root:

```powershell
uv run atlas-rag-evaluation
```

This command:

1. Loads the evaluation set.
2. Ingests the local Markdown and ticket data.
3. Runs v1, hybrid, rerank, and v2 configurations.
4. Writes [evaluation/report.md](evaluation/report.md).

The evaluation uses deterministic local embeddings and a deterministic provider,
so it does not require an external LLM API key.

The current harness calls `RAGEngine.ask_trace` directly. It is a RAG-engine
evaluation harness, not yet an HTTP-level `/ask` harness.

## Run the application

Install dependencies:

```powershell
uv sync
npm ci --prefix src/frontend
```

Create `.env`:

```powershell
Copy-Item .env.example .env
```

Set the authentication token:

```env
ATLAS_AUTH_TOKEN=replace-with-a-random-secret
```

For generated answers, set:

```env
LLM_API_KEY=your-api-key
LLM_MODEL=gpt-4o-mini
LLM_BASE_URL=https://api.openai.com/v1
```

If `LLM_API_KEY` is empty, `/ask` returns the explicit no-answer response.

Start the API:

```powershell
uv run dev
```

Start the frontend:

```powershell
npm run dev --prefix src/frontend
```

Open:

- Frontend: <http://localhost:5173>
- API docs: <http://127.0.0.1:8000/docs>
- API health: <http://127.0.0.1:8000/health>

## Access control

The API can apply a global record allowlist:

```env
ATLAS_ALLOWED_RECORD_IDS=md:api_guide,md:python_basics,ticket:1001
```

The allowlist is applied to retrieval before context generation. An empty
allowlist means no records are retrievable. This configuration is a static
allowlist; per-user or per-role authorization is not yet implemented.

## Use POST `/ask`

Replace `YOUR_ATLAS_AUTH_TOKEN` with the value from `.env`:

```powershell
curl.exe -X POST http://127.0.0.1:8000/ask `
  -H "Content-Type: application/json" `
  -H "Authorization: Bearer YOUR_ATLAS_AUTH_TOKEN" `
  --data-raw '{"question":"What checks should I follow when an API returns an error?"}'
```

Optional filters:

```json
{
  "question": "How do I define a Python function?",
  "record_type": "document",
  "source": "data/markdown/python_basics.md"
}
```

## Tests and checks

Run backend tests:

```powershell
uv run pytest -q
```

Run backend lint:

```powershell
uv run ruff check src test
```

Run the frontend build:

```powershell
npm run build --prefix src/frontend
```

Regenerate frontend API types after changing FastAPI contracts:

```powershell
npm run generate:api --prefix src/frontend
```
