"""Tests for the bounded framework-free ReAct agent."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import httpx
import pytest

from atlas_project_ai.agent import AgentConfig, AgentEngine
from atlas_project_ai.ingest.schemas import CorpusRecord
from atlas_project_ai.llm.client import ModelReply
from atlas_project_ai.multi_agent import (
    MultiAgentConfig,
    SupervisorAgentEngine,
)
from atlas_project_ai.rag import RetrievalHit


class FakeProvider:
    def __init__(self, responses: list[str], *, tokens: int = 10) -> None:
        self.responses = responses
        self.tokens = tokens
        self.calls = 0

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int,
    ) -> ModelReply:
        self.calls += 1
        return ModelReply(
            content=self.responses.pop(0),
            prompt_tokens=self.tokens,
            completion_tokens=self.tokens,
            model="fake",
        )


class FakeRAG:
    async def retrieve(
        self,
        question: str,
        *,
        allowed_record_ids: set[str] | None = None,
    ) -> tuple[list[RetrievalHit], str]:
        return [
            RetrievalHit(
                id="chunk-1",
                document="Remote work is allowed.",
                metadata={
                    "record_id": "doc-1",
                    "title": "Remote Work Policy",
                    "source": "data/markdown/policy.md",
                    "record_type": "document",
                    "chunk_index": 0,
                },
                distance=0.1,
            )
        ], question

    @staticmethod
    def _format_context(hits: list[RetrievalHit]) -> str:
        return "[1] Remote work is allowed."


def ticket_record() -> CorpusRecord:
    return CorpusRecord(
        id="ticket:1001",
        record_type="ticket",
        title="Login failure",
        content="A user cannot log in after resetting a password.",
        source="data/tickets.csv",
        metadata={"status": "open", "priority": "high"},
    )


def engine(
    responses: list[str],
    *,
    tokens: int = 10,
    config: AgentConfig | None = None,
) -> tuple[AgentEngine, FakeProvider]:
    provider = FakeProvider(responses, tokens=tokens)
    resolved_config = replace(
        config or AgentConfig(),
        checkpoint_db_path=":memory:",
    )
    agent = AgentEngine(
        provider=provider,  # type: ignore[arg-type]
        rag_engine=FakeRAG(),  # type: ignore[arg-type]
        records_provider=lambda: [ticket_record()],
        config=resolved_config,
    )
    return agent, provider


@pytest.mark.asyncio
async def test_agent_runs_knowledge_ticket_and_calculator_tools() -> None:
    agent, provider = engine(
        [
            '{"thought":"Search the policy.","action":"knowledge_search",'
            '"action_input":"remote work","answer":""}',
            '{"thought":"Find the ticket.","action":"ticket_lookup",'
            '"action_input":"1001","answer":""}',
            '{"thought":"Calculate the total.","action":"calculator",'
            '"action_input":"(10 + 5) * 2","answer":""}',
            '{"thought":"Use the observations.","action":"final",'
            '"action_input":"","answer":"Remote work is allowed [1]."}',
        ]
    )

    response = await agent.run("How does remote work work?")

    assert response.status == "completed"
    assert response.answer == "Remote work is allowed [1]."
    assert response.sources[0].id == "doc-1"
    assert [decision.action for decision in response.decision_log] == [
        "knowledge_search",
        "ticket_lookup",
        "calculator",
        "final",
    ]
    assert "Remote work is allowed" in response.decision_log[0].observation
    assert "Login failure" in response.decision_log[1].observation
    assert response.decision_log[2].observation == "30"
    assert provider.calls == 4


@pytest.mark.asyncio
async def test_ticket_lookup_honors_allowed_record_ids() -> None:
    agent, _ = engine(
        [
            '{"thought":"Find the ticket.","action":"ticket_lookup",'
            '"action_input":"1001","answer":""}',
            '{"thought":"Finish.","action":"final","action_input":"",'
            '"answer":"No matching ticket is available."}',
        ]
    )

    response = await agent.run(
        "Find ticket 1001.",
        allowed_record_ids={"ticket:other"},
    )

    assert response.decision_log[0].observation == (
        "No matching ticket found."
    )


@pytest.mark.asyncio
async def test_agent_logs_tool_http_failure() -> None:
    class FailingRAG:
        async def retrieve(
            self,
            question: str,
            *,
            allowed_record_ids: set[str] | None = None,
        ) -> tuple[list[RetrievalHit], str]:
            raise httpx.ConnectError("knowledge service unavailable")

    provider = FakeProvider(
        [
            '{"thought":"Search the policy.","action":"knowledge_search",'
            '"action_input":"remote work","answer":""}',
            '{"thought":"Finish.","action":"final","action_input":"",'
            '"answer":"I could not retrieve the policy."}',
        ]
    )
    agent = AgentEngine(
        provider=provider,  # type: ignore[arg-type]
        rag_engine=FailingRAG(),  # type: ignore[arg-type]
        records_provider=lambda: [ticket_record()],
        config=AgentConfig(checkpoint_db_path=":memory:"),
    )

    response = await agent.run("What is remote work?")

    assert response.status == "failed"
    assert response.decision_log[0].observation == (
        "Tool error: knowledge service unavailable"
    )


@pytest.mark.asyncio
async def test_agent_retries_failed_tool_step() -> None:
    class FailOnceRAG(FakeRAG):
        def __init__(self) -> None:
            self.calls = 0

        async def retrieve(
            self,
            question: str,
            *,
            allowed_record_ids: set[str] | None = None,
        ) -> tuple[list[RetrievalHit], str]:
            self.calls += 1
            if self.calls == 1:
                raise httpx.ConnectError("temporary knowledge failure")
            return await super().retrieve(
                question,
                allowed_record_ids=allowed_record_ids,
            )

    provider = FakeProvider(
        [
            '{"thought":"Search the policy.","action":"knowledge_search",'
            '"action_input":"remote work","answer":""}',
            '{"thought":"Use the policy.","action":"final","action_input":"",'
            '"answer":"Remote work is allowed [1]."}',
        ]
    )
    rag = FailOnceRAG()
    agent = AgentEngine(
        provider=provider,  # type: ignore[arg-type]
        rag_engine=rag,  # type: ignore[arg-type]
        records_provider=lambda: [ticket_record()],
        config=AgentConfig(
            max_tool_retries=1,
            checkpoint_db_path=":memory:",
        ),
    )

    response = await agent.run("What is remote work?")

    assert response.status == "completed"
    assert rag.calls == 2
    assert response.decision_log[0].retry_count == 1
    assert "Remote work is allowed" in response.decision_log[0].observation


@pytest.mark.asyncio
async def test_agent_resumes_from_sqlite_checkpoint(
    tmp_path: Path,
) -> None:
    checkpoint_path = tmp_path / "agent.sqlite"
    config = AgentConfig(
        checkpoint_db_path=str(checkpoint_path),
    )
    provider = FakeProvider(
        [
            '{"thought":"Search the policy.","action":"knowledge_search",'
            '"action_input":"remote work","answer":""}',
            '{"thought":"Finish.","action":"final","action_input":"",'
            '"answer":"Remote work is allowed [1]."}',
        ]
    )
    agent = AgentEngine(
        provider=provider,  # type: ignore[arg-type]
        rag_engine=FakeRAG(),  # type: ignore[arg-type]
        records_provider=lambda: [ticket_record()],
        config=config,
    )

    interrupted_events = [
        event
        async for event in agent.stream(
            "What is remote work?",
            thread_id="resume-test",
            interrupt_before_tool=True,
        )
    ]
    resumed_events = [
        event
        async for event in agent.stream(
            "What is remote work?",
            thread_id="resume-test",
            resume_from_interrupt=True,
        )
    ]

    assert interrupted_events[-1].value.status == "interrupted"
    assert resumed_events[-1].value.status == "completed"
    assert [decision.action for decision in resumed_events[-1].value.decision_log] == [
        "knowledge_search",
        "final",
    ]
    assert checkpoint_path.exists()


@pytest.mark.asyncio
async def test_agent_stops_on_repeated_action() -> None:
    agent, _ = engine(
        [
            '{"thought":"Search again.","action":"knowledge_search",'
            '"action_input":"remote work","answer":""}',
            '{"thought":"Search again.","action":"knowledge_search",'
            '"action_input":"remote work","answer":""}',
        ],
        config=AgentConfig(max_steps=6),
    )

    response = await agent.run("What is remote work?")

    assert response.status == "budget_exhausted"
    assert response.decision_log[-1].termination_reason == "repeated_action"


@pytest.mark.asyncio
async def test_agent_stops_at_step_budget() -> None:
    agent, _ = engine(
        [
            '{"thought":"Search.","action":"knowledge_search",'
            '"action_input":"remote work","answer":""}',
        ],
        config=AgentConfig(max_steps=1),
    )

    response = await agent.run("What is remote work?")

    assert response.status == "budget_exhausted"
    assert response.decision_log[-1].termination_reason == (
        "step_budget_exhausted"
    )


@pytest.mark.asyncio
async def test_agent_stops_when_cost_guard_is_exceeded() -> None:
    agent, _ = engine(
        [
            '{"thought":"Finish.","action":"final","action_input":"",'
            '"answer":"Done."}',
        ],
        tokens=100,
        config=AgentConfig(
            max_total_tokens=100,
            max_cost_usd=0.001,
            cost_per_1k_tokens_usd=1.0,
        ),
    )

    response = await agent.run("Complete this request.")

    assert response.status == "budget_exhausted"
    assert response.decision_log[-1].termination_reason == "cost_guard_exceeded"


@pytest.mark.asyncio
async def test_agent_logs_invalid_model_output() -> None:
    agent, _ = engine(["not-json"])

    response = await agent.run("Complete this request.")

    assert response.status == "failed"
    assert response.decision_log[0].action == "error"
    assert response.decision_log[0].termination_reason == "invalid_model_output"


@pytest.mark.asyncio
async def test_agent_rejects_final_decision_without_answer() -> None:
    agent, _ = engine(
        [
            '{"thought":"Finish.","action":"final","action_input":"",'
            '"answer":""}',
        ]
    )

    response = await agent.run("Complete this request.")

    assert response.status == "failed"
    assert response.decision_log[0].termination_reason == "invalid_model_output"


def test_calculator_rejects_unsafe_expression() -> None:
    with pytest.raises(ValueError, match="too large"):
        AgentEngine._calculate("2 ** 1001")


@pytest.mark.asyncio
async def test_agent_stream_emits_trace_then_done() -> None:
    agent, _ = engine(
        [
            '{"thought":"Finish.","action":"final","action_input":"",'
            '"answer":"Done."}',
        ]
    )

    events = [
        event
        async for event in agent.stream("Complete this request.")
    ]

    assert any(event.kind == "trace" for event in events)
    assert any(event.kind == "graph" for event in events)
    assert events[-1].kind == "done"


@pytest.mark.asyncio
async def test_supervisor_approval_gate_resumes_after_approval(
    tmp_path: Path,
) -> None:
    write_calls: list[dict[str, object]] = []

    async def external_write(action: dict[str, object]) -> str:
        write_calls.append(action)
        return "external write completed"

    provider = FakeProvider(
        [
            "External write completed: external write completed.",
        ]
    )
    agent = SupervisorAgentEngine(
        provider=provider,  # type: ignore[arg-type]
        rag_engine=FakeRAG(),  # type: ignore[arg-type]
        records_provider=lambda: [ticket_record()],
        external_write=external_write,
        config=MultiAgentConfig(
            checkpoint_db_path=str(tmp_path / "supervisor.sqlite")
        ),
    )

    interrupted = [
        event
        async for event in agent.stream(
            "Update ticket 1001 status.",
            thread_id="approval-test",
        )
    ]
    resumed = [
        event
        async for event in agent.stream(
            "Update ticket 1001 status.",
            thread_id="approval-test",
            resume_from_interrupt=True,
            approval=True,
        )
    ]

    assert interrupted[-1].value.status == "awaiting_approval"
    assert any(event.kind == "approval" for event in interrupted)
    assert resumed[-1].value.status == "completed"
    assert len(write_calls) == 1
    assert "external write completed" in resumed[-1].value.answer


@pytest.mark.asyncio
async def test_supervisor_approval_denial_skips_external_write(
    tmp_path: Path,
) -> None:
    write_calls: list[dict[str, object]] = []

    async def external_write(action: dict[str, object]) -> str:
        write_calls.append(action)
        return "should not run"

    agent = SupervisorAgentEngine(
        provider=FakeProvider([]),  # type: ignore[arg-type]
        rag_engine=FakeRAG(),  # type: ignore[arg-type]
        records_provider=lambda: [ticket_record()],
        external_write=external_write,
        config=MultiAgentConfig(
            checkpoint_db_path=str(tmp_path / "denied.sqlite")
        ),
    )

    [
        event
        async for event in agent.stream(
            "Close ticket 1001.",
            thread_id="denied-test",
        )
    ]
    resumed = [
        event
        async for event in agent.stream(
            "Close ticket 1001.",
            thread_id="denied-test",
            resume_from_interrupt=True,
            approval=False,
        )
    ]

    assert resumed[-1].value.status == "approval_denied"
    assert write_calls == []
