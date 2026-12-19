# Atlas Copilot

Atlas Copilot is an authenticated RAG application for support documents,
tickets, and API records.

## Day 13: LangChain Core and Orchestration Primitives

Day 13 revisits the hand-written RAG pipeline and ports it onto composable
LangChain runnables while preserving behaviour and visibility.

The final outcome is:

- RAG runs on LCEL.
- Prompt, model, parser, and retriever steps are composable runnables.
- Conversation memory is bounded per conversation ID.
- The React UI receives streamed answer tokens through server-sent events.
- LangSmith traces the complete request, including retrieval and generation.
- The refactor matches the previous RAG evaluation scores.

### Guiding questions

- **Which parts map cleanly onto runnables?** Prompt formatting, model
  invocation, output parsing, and retriever orchestration map cleanly.
- **Which parts resist the abstraction?** ACL filtering, hybrid retrieval,
  reranking, citation validation, and the final response contract still need
  explicit application logic.
- **What should memory remember?** Keep only the latest questions and
  successful grounded answers for the active conversation.
- **What should memory forget?** Do not retain retrieved context, citations,
  failed answers, or turns older than the configured limit.
- **What does a good trace answer?** A trace shows the request tree, inputs
  and outputs at each step, timing, errors, and the conversation thread.
- **How do you verify behaviour?** Compare retrieval, citation validation,
  streaming, memory, and the deterministic evaluation report before and after
  the refactor.

### LCEL pipeline

The RAG engine uses:

- A retriever runnable for hybrid search, reranking, ACL filters, and query
  rewriting.
- A prompt runnable for grounded context, the current question, and bounded
  conversation history.
- A model runnable for configured LLM invocation.
- A parser runnable for converting model output to text.
- A request-level LangSmith trace that groups retrieval, rewrite, prompt,
  model, parser, and response steps under one root run.

Conversation memory is bounded to the latest six turns per conversation ID.
Only questions and successful grounded answers are stored. Retrieved context,
citations, and older turns are not retained.

The React UI consumes `POST /ask/stream` as server-sent events. Token events
update the assistant message while the final `done` event supplies the grounded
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

Agent traces are addressed to `atlas-project-ai` in the `local` environment.
Do not set `LANGCHAIN_PROJECT`, `LANGCHAIN_SESSION`, or `LANGSMITH_PROJECT`
when using agent addressing. The API removes those legacy project variables
when it starts.

Never commit `.env` or share a LangSmith API key.

### Commands used for Day 13

From the repository root:

Install or refresh Python dependencies:

```powershell
uv sync
```

Install frontend dependencies:

```powershell
npm ci --prefix src/frontend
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

Run the focused backend tests:

```powershell
uv run pytest test/test_rag.py test/test_api_endpoints.py
```

Run the full backend test suite:

```powershell
uv run pytest
```

Run backend lint:

```powershell
uv run ruff check src test
```

Run the frontend tests:

```powershell
npm test --prefix src/frontend
```

Build the frontend:

```powershell
npm run build --prefix src/frontend
```

The frontend runs at <http://localhost:5173>. The API runs at
<http://127.0.0.1:8001>.

### LangSmith conflict check

If the API reports that both a project and an agent address are set, verify
the process environment and remove the legacy project destination:

```powershell
Get-ChildItem Env: | Where-Object {
  $_.Name -in @(
    'LANGCHAIN_PROJECT',
    'LANGCHAIN_SESSION',
    'LANGSMITH_PROJECT',
    'LANGSMITH_AGENT_ID',
    'LANGSMITH_AGENT_ENVIRONMENT'
  )
}
```

The application now removes legacy project variables during startup when
`LANGSMITH_AGENT_ID` and `LANGSMITH_AGENT_ENVIRONMENT` are configured.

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

Start the API and frontend with the commands in
[Commands used for Day 13](#commands-used-for-day-13).

Open:

- Frontend: <http://localhost:5173>
- API docs: <http://127.0.0.1:8001/docs>
- API health: <http://127.0.0.1:8001/health>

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
curl.exe -X POST http://127.0.0.1:8001/ask `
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

## Regenerate frontend API types

After changing FastAPI contracts:

```powershell
npm run generate:api --prefix src/frontend
```

## Tests and checks

The Day 13 command list above includes the focused tests, full backend suite,
backend lint, frontend tests, and frontend build. The original short-form
commands remain useful:

```powershell
uv run pytest -q
uv run ruff check src test
npm run build --prefix src/frontend
```
