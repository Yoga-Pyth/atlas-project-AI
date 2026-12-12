
# Atlas Copilot

Atlas Copilot is an enterprise support and
knowledge copilot project.

## Features

- Python project structure
- Reproducible environment using uv
- Code quality using Ruff
- Testing using Pytest
- Command-line interface

## Requirements

- Python 3.11 or later
- uv

## Installation

Clone the repository and enter the project folder.

Install dependencies:

    uv sync

## Run the application

    uv run atlas --version

## Run tests

    uv run pytest

## Code quality

    uv run ruff check .

## Architecture

The project architecture will grow to include:

- API
- Document ingestion
- Domain models
- AI agents
- React frontend

## Development

This project is being developed as part
of the Python to Agentic AI program.

# Atlas Copilot – Day 2
## Domain Models & Quality Gate

**Program:** Python to Agentic AI – Accelerated Full-Stack Engineering Program  
**Module:** M1 – Python Foundations for AI Engineers  
**Day:** 2 – Typed, Testable, Reviewable Python

---

## 1. Project Overview

Atlas Copilot is an AI-powered support assistant project.

Day 2 focuses on creating typed Python domain models, custom exception handling, automated unit testing, and code-quality checks.

The goal is to build a reliable and maintainable Python foundation for future AI agent development.

## 2. Project Objectives

- Create typed domain models using Python dataclasses.
- Implement custom exception handling.
- Validate input data and prevent invalid objects.
- Write unit tests using pytest.
- Achieve a minimum of 80% test coverage.
- Perform static type checking using mypy.
- Maintain code quality using Ruff.
- Manage dependencies and project execution using uv.

## 3. Project Structure

```text
atlas-project-AI/
│
├── src/
│   └── atlas/
│       ├── __init__.py
│       ├── models/
│       │   ├── __init__.py
│       │   ├── ticket.py
│       │   ├── document.py
│       │   ├── answer.py
│       │   └── agent_run.py
│       │
│       └── exceptions/
│           ├── __init__.py
│           └── errors.py
│
├── tests/
│   ├── test_ticket.py
│   ├── test_document.py
│   ├── test_answer.py
│   ├── test_agent_run.py
│   └── test_errors.py
│
├── .vscode/
│   └── settings.json
│
├── pyproject.toml
├── uv.lock
└── README.md
```

## 4. Domain Models

### Ticket

Represents customer support tickets.

Fields:
- ticket_id
- title
- description
- status
- priority

### Document

Represents knowledge-base documents.

Fields:
- document_id
- title
- content
- source

### Answer

Represents AI-generated answers.

Fields:
- answer_id
- ticket_id
- text
- confidence

### AgentRun

Tracks AI agent execution.

Fields:
- run_id
- agent_name
- status
- started_at
- finished_at

## 5. Custom Exception Hierarchy

The project implements a custom exception hierarchy.

```text
AtlasError
│
├── ModelValidationError
├── ResourceNotFoundError
└── AgentExecutionError
```

| Exception | Description |
|---|---|
| AtlasError | Base exception |
| ModelValidationError | Invalid model data |
| ResourceNotFoundError | Requested resource not found |
| AgentExecutionError | Agent execution failure |

## 6. Technologies Used

| Technology | Purpose |
|---|---|
| Python | Programming language |
| uv | Package and project management |
| Dataclasses | Domain model creation |
| Pytest | Unit testing |
| Pytest-Cov | Test coverage |
| Mypy | Static type checking |
| Ruff | Code quality and linting |
| Git | Version control |
| GitHub | Repository management |

---

## 7. Install and Configure uv

### Step 1: Install uv

```bash
pip install uv
```

### Step 2: Check uv version

```bash
uv --version
```

### Step 3: Initialize a packaged Python project

For a new project only:

```bash
uv init --package
```

For the existing Atlas Copilot repository, continue using the existing project configuration.

### Step 4: Install development dependencies

Install Ruff and pytest:

```bash
uv add --dev ruff pytest
```

Install mypy:

```bash
uv add --dev mypy
```

Install pytest and coverage support:

```bash
uv add --dev pytest pytest-cov
```

### Step 5: Synchronize dependencies

```bash
uv lock
```

```bash
uv sync
```

`uv sync` installs the dependencies defined in the project configuration and synchronizes the virtual environment.

---

## 8. Running the Project

Check the Atlas Copilot application version:

```bash
uv run atlas --version
```

Run the tests:

```bash
uv run pytest
```

Run tests in verbose mode:

```bash
uv run pytest -v
```

---

## 9. Running Unit Tests and Coverage

Run all test files:

```bash
uv run pytest tests/ -v
```

Run tests with coverage:

```bash
uv run pytest --cov=atlas --cov-report=term-missing
```

Enforce the minimum 80% coverage requirement:

```bash
uv run pytest --cov=atlas --cov-report=term-missing --cov-fail-under=80
```

The coverage gate fails when measured test coverage is below 80%.

---

## 10. Static Type Checking Using Mypy

Check Python type annotations:

```bash
uv run mypy src/atlas
```

Expected result:

```text
Success: no issues found
```

---

## 11. Code Quality Checks Using Ruff

### Check linting errors

```bash
uv run ruff check .
```

### Automatically fix supported linting issues

```bash
uv run ruff check . --fix
```

### Format Python files

```bash
uv run ruff format .
```

### Verify formatting

```bash
uv run ruff format --check .
```

Expected result:

```text
All checks passed!
```

---

## 12. Day 2 Quality Gate

Before submitting the project, execute the following commands:

### Unit tests and coverage

```bash
uv run pytest --cov=atlas --cov-report=term-missing --cov-fail-under=80
```

### Mypy

```bash
uv run mypy src/atlas
```

### Ruff linting

```bash
uv run ruff check .
```

### Ruff formatting

```bash
uv run ruff format --check .
```

### Quality Gate Requirements

- All unit tests must pass.
- Test coverage must be at least 80%.
- Mypy must report no type errors.
- Ruff must report no linting errors.
- Python files must follow consistent formatting.

---

## 13. Git and GitHub Commands

### Create a Day 2 development branch

```bash
git checkout -b day-2-domain-models
```

### Check modified files

```bash
git status
```

### Stage all changes

```bash
git add .
```

### Commit changes

```bash
git commit -m "Complete Day 2 domain models and quality gates"
```

### Push the branch to GitHub

```bash
git push -u origin day-2-project
```

### Create a Pull Request

1. Open the Atlas Copilot repository on GitHub.
2. Select Compare & Pull Request.
3. Set the base branch to `main`.
4. Set the compare branch to `day-2-project`.
5. Enter the title: `day-2-project and Quality Gates`.
6. Click Create Pull Request.
7. Review and merge after approval.

---

# Atlas Copilot – Day 3
## Data Ingestion Pipeline

Run the following commands from the project root:

| Step | Command | Purpose |
|---|---|---|
| 1 | `uv sync` | Install dependencies |
| 2 | `uv run atlas-ingest` | Run ingestion and write the corpus to `data/corpus.json` |
| 3 | `uv run pytest` | Run tests |
| 4 | `uv run pytest --cov=atlas_project_ai --cov-report=term-missing` | Check coverage |
| 5 | `uv run ruff check .` | Check code quality |
| 6 | `uv run ruff format .` | Format code |

