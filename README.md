# Atlas Copilot

Atlas Copilot is an authenticated RAG application for support documents,
tickets, and API records.

## Day 17: MCP and Enterprise Tool Integration

Day 17 exposes the Atlas read tools through the standard MCP protocol:

- `knowledge_search` requires `atlas:knowledge:read`.
- `ticket_lookup` requires `atlas:tickets:read`.

The MCP server does not expose ticket mutation or external-write operations.
Consequential writes remain in the supervisor approval gate. MCP tool output
is sanitized before it reaches the agent, and prompt-injection text is blocked.

Enable the in-process MCP client with:

```powershell
$env:ATLAS_MCP_ENABLED="true"
$env:ATLAS_MCP_TOKEN="<long-random-secret>"
uv run dev
```

Run the standalone MCP stdio server with:

```powershell
uv run atlas-mcp
```

Use an MCP host configuration that grants only the scopes needed by the
workflow. Do not grant write or administrative scopes to read-only agents.

## Day 16: Supervisor, Specialists & Approval Gates

Day 16 converts Atlas Copilot into a supervisor-led team of specialists.
The supervisor routes work over shared state to a Researcher, Resolver, and
Writer. A human approval gate pauses before any consequential external write.

### Specialist roles

- **Researcher** searches the Atlas knowledge base and records evidence.
- **Resolver** resolves ticket context and proposes consequential writes.
- **Writer** creates the final grounded response.

The supervisor routes work in order: Researcher -> Resolver -> approval gate
when needed -> Writer -> finalize. Each specialist has a scoped role and only
the tools needed for that role.

### Approval gate

The Resolver proposes an external write when a request contains a
consequential action such as update, close, assign, create, send, or notify.
The approval gate interrupts the graph and emits an approval request
containing the action, target, summary, reason, and payload.

The run remains checkpointed while it waits. Approving resumes the graph,
executes the approved write, and routes to the Writer. Denying skips the write
and returns an `approval_denied` response.

Approved writes are appended to `data/external_writes.jsonl` by the API
adapter. The adapter can be replaced by a real external service without
changing the graph.

### React approval UI

The React client receives `approval` SSE events and renders:

- Proposed action and target
- Human-readable summary and reason
- Approve and Deny buttons

The selected decision resumes the same checkpointed conversation thread.

### Commands used

Run the focused backend tests:

```powershell
uv run pytest -q test/test_agent.py test/test_api_endpoints.py
```

Run the complete backend suite:

```powershell
uv run pytest -q
```

Run backend lint:

```powershell
uv run ruff check src test
```

Run the focused frontend tests:

```powershell
npm --prefix src/frontend exec vitest run `
  src/test/chatService.test.ts `
  src/test/useChat.test.tsx `
  src/test/UI.test.tsx
```

Run the complete frontend build:

```powershell
npm run build --prefix src/frontend
```

The frontend build runs tests, TypeScript checks, the Vite production build,
and the bundle-budget check.


## Day 15: LangGraph - Stateful, Resumable Agents

Day 15 converts Atlas Copilot's hand-written ReAct loop into an explicit
LangGraph state machine. Atlas Agent v2 is inspectable, checkpointed, and
resumable.

The graph has explicit state, nodes, and conditional edges:

- `decide` requests the next model decision.
- `execute_tool` runs one of the three Atlas tools.
- `retry_tool` retries a failed tool step.
- `finalize` creates the final response.

### State and checkpoints

The graph state stores the question, allowed record IDs, current step,
decision log, seen actions, token and cost totals, knowledge hits, tool retry
state, interrupt state, and final response.

The checkpointer uses `langgraph-checkpoint-sqlite`, so checkpoints are written
to `data/agent_checkpoints.sqlite` and survive a process restart. The
`thread_id` is the conversation ID used by the API.

### Retry and resumability

A failed tool step follows a conditional retry branch. The graph retries once
by default, then terminates with a failed decision if the tool still fails.

A run can be interrupted before tool execution and resumed from the last
SQLite checkpoint. The API accepts `interrupt`, `resume`, and
`resume_interrupt` request flags:

- `interrupt=true` pauses before the first tool call.
- `resume=true` resumes from the persisted checkpoint.
- `resume_interrupt=true` resumes a pending interrupt.

### Graph event streaming

`POST /agent/stream` sends:

- `graph` events for node start, completion, failure, retry, interruption,
  and resume.
- `trace` events for each completed agent decision.
- `done` for the final response or interrupted run.

The React client stores graph events on the assistant message and renders an
expandable `Agent progress` section. The existing `Agent decision trace`
section continues to show concise decisions and observations.

### Commands used

Install the LangGraph and SQLite checkpoint dependencies:

```powershell
uv add langgraph langgraph-checkpoint-sqlite
```

Run the focused backend tests:

```powershell
uv run pytest -q test/test_agent.py test/test_api_endpoints.py
```

Run the complete backend suite:

```powershell
uv run pytest -q
```

Run backend lint:

```powershell
uv run ruff check src test
```

Build the Python package:

```powershell
uv build
```

Do not use `uv run build`; `build` is not a project script or executable.

Run the focused frontend tests:

```powershell
npm --prefix src/frontend exec vitest run `
  src/test/chatService.test.ts `
  src/test/useChat.test.tsx `
  src/test/UI.test.tsx
```

Run the complete frontend build:

```powershell
npm run build --prefix src/frontend
```

The frontend build runs tests, TypeScript checks, the Vite production build,
and the bundle-budget check.



Day 14 introduces the first real agent in Atlas Copilot. Until now, Atlas
Copilot has followed fixed pipelines. Atlas Agent v1 uses a ReAct-style
reason-act-observe loop that decides when to search the knowledge base, look
up a ticket, perform a calculation, or finish.

The agent is framework-free. Its autonomy is limited by a step budget,
termination rules, a token/cost guard, repeated-action detection, and a full
decision log.

### The brief

The final outcome is:

- A bounded ReAct reason-act-observe loop runs without a framework.
- The agent has three tools:
  - `knowledge_search` searches the Atlas knowledge base.
  - `ticket_lookup` finds tickets by ID or text.
  - `calculator` evaluates numeric expressions safely.
- The loop has a step budget, termination conditions, and a cost guard.
- Every step writes a decision log that can diagnose a failed run.
- The React client receives and renders the agent's reasoning trace live.

### Guiding questions

#### When is an agent justified?

Use an agent when the request needs several decisions and the next action is
not known in advance. Combining a knowledge search, ticket lookup, and
calculation is a good fit.

Use a simple chain or workflow when the required steps and order are already
known. A fixed workflow is cheaper, faster, and easier to verify.

#### How could the loop run away?

The loop can use too many steps, repeat the same tool call, consume excessive
tokens or cost, return invalid decisions, or attempt unsafe calculations.

The guards are:

- A configured step budget stops excessive loops.
- Repeated-action detection stops the same action and input from recurring.
- A token/cost guard stops expensive runs.
- Invalid model output and provider failures are logged and terminated.
- A small explicit expression parser prevents arbitrary Python execution.

#### What should be logged?

Each decision records:

- Step number
- Short decision summary
- Selected action
- Tool input
- Observation
- Prompt, completion, and total token counts
- Estimated cost
- Termination reason, when one applies

The log is designed to diagnose failed runs without exposing raw provider
payloads.

#### How much reasoning should the user see?

The React client shows a concise decision trace rather than hidden chain-of-
thought details. Each live step shows the decision summary, selected action,
input, observation, and stop reason.

### Agent guards and termination

The loop stops when:

- The model selects `final`.
- The configured step budget is reached.
- The token or estimated-cost guard is exceeded.
- The same action and input are repeated.
- The model returns invalid JSON.
- The provider or tool fails.

The calculator does not call Python `eval`. It accepts only a bounded numeric
expression with arithmetic operators.

### Live trace in the React client

`POST /agent/stream` sends server-sent events:

- `trace` contains one completed agent decision and observation.
- `done` contains the final answer, citations, status, and complete decision
  log.

The React chat stores each live `trace` event on the assistant message and
renders an expandable `Agent decision trace` section.

## Commands used

Run these commands from the repository root.

### Focused backend validation

```powershell
uv run pytest -q test/test_agent.py test/test_api_endpoints.py
```

### Full backend validation

```powershell
uv run pytest -q
```

### Backend lint

```powershell
uv run ruff check src test
```

### Focused frontend validation

```powershell
npm --prefix src/frontend exec vitest run `
  src/test/chatService.test.ts `
  src/test/useChat.test.tsx `
  src/test/UI.test.tsx
```

### Frontend build and complete test validation

```powershell
npm run build --prefix src/frontend
```

The frontend build runs the complete test suite, TypeScript checks, the Vite
production build, and the bundle-budget check.

### Run locally

Start the API:

```powershell
uv run dev
```

Start the frontend in a second terminal:

```powershell
npm run dev --prefix src/frontend
```

The API runs at <http://127.0.0.1:8001>, and the frontend runs at
<http://localhost:5173>.
