# Day 5 – First Contact with LLMs: Reliable Model Calls

## Project: Atlas Copilot

### 1. Overview

Day 5 focuses on integrating a Large Language Model (LLM) into the Atlas Copilot application.

The goal is to create a reliable LLM integration that can summarize customer support tickets and return structured, validated responses.

The implementation includes:
- Provider-independent LLM client.
- LLM response schema validation.
- Automatic retry for invalid model responses.
- Request timeout handling.
- Cost-limit enforcement.
- Token usage and cost tracking.
- Unit tests for successful and failed model responses.

### 2. Technologies Used

- Python
- FastAPI
- Pydantic
- HTTPX
- SQLite
- Pytest
- uv
- OpenAI-compatible API

### 3. Project Structure

```text
atlas-project-AI/
│
├── src/
│   └── atlas/
│       ├── api/
│       │   ├── main.py
│       │   └── summarize.py
│       │
│       ├── llm/
│       │   ├── __init__.py
│       │   ├── client.py
│       │   ├── providers.py
│       │   ├── schemas.py
│       │   ├── service.py
│       │   └── telemetry.py
│       │
│       └── models/
│
├── tests/
│   ├── test_llm_schemas.py
│   ├── test_llm_service.py
│   ├── test_ticket.py
│   ├── test_document.py
│   ├── test_answer.py
│   ├── test_agent_run.py
│   └── test_errors.py
│
├── data/
│
├── .env
├── .env.example
├── .gitignore
├── pyproject.toml
└── README.md
```

*The structure above shows the expected Day 5 files alongside the existing project files. Keep your existing Day 1–4 files.*

### 4. Day 5 Implementation

#### 4.1 LLM Client – `client.py`

Defines the common interface for communicating with different LLM providers.

Responsibilities:
- Define the LLM provider protocol.
- Store model response information.
- Capture prompt and completion token usage.
- Allow different providers to use the same interface.

#### 4.2 LLM Provider – `providers.py`

Implements communication with an OpenAI-compatible API.

Responsibilities:
- Send requests to the model API.
- Handle API authentication.
- Receive model responses.
- Extract token usage.
- Apply request timeout settings.

#### 4.3 LLM Schemas – `schemas.py`

Defines Pydantic models for validating input and output data.

The summary response contains:

```json
{
  "severity": "high",
  "category": "billing",
  "entities": ["customer", "order"],
  "summary": "The customer reports being charged twice."
}
```

Supported severity levels:
- low
- medium
- high
- critical

#### 4.4 LLM Service – `service.py`

Contains the main summarization business logic.

Responsibilities:
- Send customer ticket text to the LLM.
- Parse the model response.
- Validate the response using Pydantic.
- Retry when the model returns invalid output.
- Enforce configured cost limits.
- Record token usage and cost telemetry.

#### 4.5 Telemetry – `telemetry.py`

Stores LLM request information in an SQLite database.

Tracked information:
- Request ID
- Ticket ID
- Model name
- Prompt tokens
- Completion tokens
- Total tokens
- Estimated cost
- Request status
- Number of attempts
- Error details
- Request timestamp

#### 4.6 Summarization API – `summarize.py`

Creates the following endpoint:

```http
POST /summarize
```

Example request:

```json
{
  "ticket_id": "TICKET-101",
  "text": "The customer reports that they were charged twice for the same order. They want a refund."
}
```

Example response structure:

```json
{
  "request_id": "generated-request-id",
  "severity": "high",
  "category": "billing",
  "entities": ["customer", "order"],
  "summary": "The customer reports a duplicate charge and requests a refund.",
  "usage": {
    "prompt_tokens": 100,
    "completion_tokens": 40,
    "total_tokens": 140
  }
}
```

The exact response values depend on the model output.

### 5. Environment Configuration

Create a `.env` file in the project root.

```env
LLM_API_KEY=your_api_key_here
LLM_MODEL=gpt-4o-mini
LLM_BASE_URL=https://api.openai.com/v1
LLM_TIMEOUT_SECONDS=20
LLM_COST_CAP_USD=0.02
LLM_INPUT_USD_PER_MILLION=0.15
LLM_OUTPUT_USD_PER_MILLION=0.60
LLM_MAX_OUTPUT_TOKENS=500
```

**Important:**
- Replace `your_api_key_here` with your actual API key.
- Never commit your `.env` file to GitHub.
- The pricing values above are example configuration values. Check your provider's current pricing before using them.
- Ensure `.env` is listed in `.gitignore`.

### 6. Installation Commands

Run these commands from the project root directory in Windows PowerShell.

#### Step 1: Activate the project environment

```powershell
uv sync
```

#### Step 2: Install required packages

```powershell
uv add httpx python-dotenv
```

#### Step 3: Install testing dependency

```powershell
uv add --dev pytest-asyncio
```

### 7. Testing Commands

Run the following commands to test the Day 5 implementation.

#### Run all project tests

```powershell
uv run pytest -v
```

#### Test LLM schemas

```powershell
uv run pytest tests/test_llm_schemas.py -v
```

#### Test LLM service

```powershell
uv run pytest tests/test_llm_service.py -v
```

#### Run tests with detailed output

```powershell
uv run pytest -vv
```

#### Run Ruff code checks (if Ruff is installed)

```powershell
uv run ruff check .
```

### 8. Run the FastAPI Application

Start the application using:

```powershell
uv run uvicorn atlas.api.main:app --reload
```

Open the following URL in your browser:

```text
http://127.0.0.1:8000/docs
```

Use Swagger UI to test the summarization endpoint.

### 9. API Testing

**Endpoint:**

```http
POST /summarize
```

**Request body:**

```json
{
  "ticket_id": "TICKET-101",
  "text": "The customer reports that they were charged twice for the same order. They want a refund."
}
```

**Expected behaviour:**
1. Accept customer ticket text.
2. Send the text to the configured LLM provider.
3. Receive the model response.
4. Validate the response against the Pydantic schema.
5. Retry if the response is invalid.
6. Return the validated summary.
7. Store token usage and estimated cost in SQLite.

### 10. Error Handling

The implementation handles important failure scenarios.

| Scenario | Expected behaviour |
|---|---|
| Invalid JSON from model | Retry the request |
| Invalid response schema | Retry the request |
| Repeated invalid responses | Return an error |
| Cost limit exceeded | Reject the request |
| Model timeout | Return a timeout error |
| LLM service not configured | Return HTTP 503 |

### 11. Git Commands

Create a separate branch for Day 5:

```powershell
git switch -c day-5-reliable-llm
```

Check the modified files:

```powershell
git status
```

Add the changes:

```powershell
git add .
```

Commit the changes:

```powershell
git commit -m "Add Day 5 reliable LLM integration"
```

Push the branch to GitHub:

```powershell
git push -u origin day-5-reliable-llm
```

After pushing, create a Pull Request on GitHub to merge the Day 5 branch into the main development branch.

### 12. Day 5 Learning Outcomes

After completing Day 5, I learned how to:

- Integrate an LLM into a Python application.
- Create a provider-independent LLM client.
- Work with OpenAI-compatible APIs using HTTPX.
- Validate model responses using Pydantic.
- Implement retry logic for invalid responses.
- Configure API request timeouts.
- Apply estimated cost limits.
- Track token usage and request costs using SQLite.
- Write unit tests for LLM services.
- Expose LLM functionality through FastAPI.

### 13. Conclusion

Day 5 introduces reliable LLM integration into the Atlas Copilot project.

The application can now accept customer ticket text, generate structured summaries using an LLM, validate the output, handle invalid responses, and record token usage and estimated costs.

This implementation provides the foundation for building more advanced AI-powered ticket analysis and automation features in the upcoming project days.