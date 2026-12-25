# Atlas Copilot — Day 18

## Evaluation, Observability, Guardrails & Cost

A system that cannot be measured cannot be trusted. Day 18 adds an evaluation
suite for Atlas Agent, production-style tracing and latency/token/cost
metrics, input and output guardrails, and a CI regression gate for backend
and frontend changes.

## Guiding questions

### What separates a good run from a lucky one?

Both the final answer and the path matter. Atlas's trajectory suite checks
selected tools, tool observations, and final status/answer, not just answer
text.

### Where might an automated judge mislead us?

The 30 trajectory cases use deterministic fixtures and do not call a live
model. This makes the CI checks repeatable, but does not measure live-model
answer quality or replace human review. Review agent traces and failures;
fixtures cannot represent every real request.

### Which guardrails are worth their cost?

Inputs are checked for instruction overrides and unsupported control
characters. Emails, US phone numbers, and Social Security numbers are
redacted. Untrusted tool output and client responses are filtered. Streamed
output is buffered until checks complete, trading some token-by-token
immediacy for protection across chunk boundaries. Use the trajectory tests
and latency/cost metrics when reviewing guardrail changes. Pattern filters
can also block benign text, so examine their user-visible impact.

### What should make CI fail?

Backend lint or test failures, trajectory/security test failures, frontend
test failures, TypeScript errors, production build failures, and bundle-budget
regressions fail CI. To block merges, configure GitHub branch protection to
require the **CI quality gate / quality** status check.

## Evaluation suite

The 30 deterministic agent trajectory cases are in
`evaluation/agent_trajectory_cases.json`. Offline replays verify tool
sequences, observations, and final outcomes. They test orchestration and
behavior, not live LLM answer quality.

Run the trajectory and guardrail tests:

```powershell
uv run pytest -q test\test_agent_evaluation.py test\test_guardrails.py
```

## Tracing and metrics

`POST /agent/stream` emits agent progress and decision events. Optional
LangSmith tracing can be enabled with `LANGSMITH_API_KEY`. Agent run
aggregates are stored in SQLite without prompt or answer text.

The authenticated `GET /observability` endpoint returns run count, average
and p95 latency, prompt/completion/total tokens, estimated cost, and status
counts for a 1-720 hour window. Example for the last 24 hours:

```powershell
curl.exe -H "Authorization: Bearer $env:ATLAS_AUTH_TOKEN" `
  "http://127.0.0.1:8001/observability?hours=24"
```

These metrics provide operational evidence; they are not a standalone
quality score.

## Guardrails

The shared guardrail layer rejects instruction-override inputs and unsupported
control characters, redacts common PII, and blocks recognized prompt-injection
text in untrusted tool output. Agent and RAG responses are sanitized before
they reach clients.

## CI regression gate

`.github/workflows/ci.yml` runs backend lint and tests, including the
trajectory suite, then frontend tests, TypeScript checks, the production
build, and the bundle-budget check on pushes and pull requests. Require the
workflow status check in GitHub branch protection to prevent merging changes
that fail the gate.

## Commands

Run from the repository root.

Install project dependencies:

```powershell
uv sync --all-groups
npm ci --prefix src/frontend
```

Run the complete backend tests and lint:

```powershell
uv run pytest -q
uv run ruff check src test
```

Run frontend tests, type checks, the production build, and the bundle-budget
check:

```powershell
npm run build --prefix src/frontend
```
