"""Supervisor-led specialist agents with a human approval gate."""

from __future__ import annotations

import inspect
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, TypedDict
from uuid import uuid4

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from atlas_project_ai.api.schemas import (
    AgentApprovalRequest,
    AgentGraphEvent,
    AgentResponse,
)
from atlas_project_ai.guardrails import sanitize_untrusted_text
from atlas_project_ai.ingest.schemas import CorpusRecord
from atlas_project_ai.llm.client import LLMProvider
from atlas_project_ai.rag import RAGEngine

ExternalWrite = Callable[[dict[str, Any]], Any | Awaitable[Any]]


@dataclass(frozen=True)
class MultiAgentConfig:
    checkpoint_db_path: str = "data/agent_checkpoints.sqlite"
    max_steps: int = 8

    def __post_init__(self) -> None:
        if not self.checkpoint_db_path.strip():
            raise ValueError("checkpoint_db_path cannot be empty")
        if self.max_steps < 1:
            raise ValueError("max_steps must be at least 1")


@dataclass(frozen=True)
class MultiAgentStreamEvent:
    kind: Literal["graph", "approval", "done"]
    value: AgentGraphEvent | AgentApprovalRequest | AgentResponse


class MultiAgentState(TypedDict):
    question: str
    allowed_record_ids: list[str] | None
    thread_id: str
    completed_roles: list[str]
    route: str
    research: str
    resolution: str
    pending_write: dict[str, Any] | None
    approval: bool | None
    write_result: str
    draft: str
    step: int
    status: Literal[
        "running",
        "completed",
        "awaiting_approval",
        "approval_denied",
        "failed",
    ]
    response: dict[str, Any] | None


class SupervisorAgentEngine:
    """Coordinate Researcher, Resolver, and Writer specialists."""

    def __init__(
        self,
        provider: LLMProvider,
        rag_engine: RAGEngine,
        records_provider: Callable[[], list[CorpusRecord]],
        external_write: ExternalWrite,
        *,
        config: MultiAgentConfig | None = None,
        mcp_client: Any | None = None,
    ) -> None:
        self.provider = provider
        self.rag_engine = rag_engine
        self.records_provider = records_provider
        self.external_write = external_write
        self.config = config or MultiAgentConfig()
        self.mcp_client = mcp_client

    async def run(
        self,
        question: str,
        *,
        allowed_record_ids: set[str] | None = None,
        thread_id: str | None = None,
        approval: bool | None = None,
        resume_from_checkpoint: bool = False,
        resume_from_interrupt: bool = False,
    ) -> AgentResponse:
        response: AgentResponse | None = None
        async for event in self.stream(
            question,
            allowed_record_ids=allowed_record_ids,
            thread_id=thread_id,
            approval=approval,
            resume_from_checkpoint=resume_from_checkpoint,
            resume_from_interrupt=resume_from_interrupt,
        ):
            if event.kind == "done" and isinstance(event.value, AgentResponse):
                response = event.value
        if response is None:
            raise RuntimeError("Supervisor stream ended without a response")
        return response

    async def stream(
        self,
        question: str,
        *,
        allowed_record_ids: set[str] | None = None,
        thread_id: str | None = None,
        approval: bool | None = None,
        resume_from_checkpoint: bool = False,
        resume_from_interrupt: bool = False,
    ) -> AsyncIterator[MultiAgentStreamEvent]:
        if resume_from_checkpoint and resume_from_interrupt:
            raise ValueError(
                "Choose checkpoint resume or interrupt resume, not both."
            )
        if (
            resume_from_checkpoint or resume_from_interrupt
        ) and not thread_id:
            raise ValueError("A thread ID is required to resume a supervisor run.")
        if resume_from_interrupt and approval is None:
            raise ValueError("Approval is required to resume an approval gate.")

        resolved_thread_id = thread_id or str(uuid4())
        checkpoint_path = Path(self.config.checkpoint_db_path)
        if checkpoint_path.parent != Path("."):
            checkpoint_path.parent.mkdir(parents=True, exist_ok=True)

        async with AsyncSqliteSaver.from_conn_string(
            str(checkpoint_path)
        ) as saver:
            await saver.setup()
            graph = self._build_graph(saver)
            config = {"configurable": {"thread_id": resolved_thread_id}}
            graph_input: dict[str, Any] | Command | None
            if resume_from_checkpoint:
                graph_input = None
            elif resume_from_interrupt:
                graph_input = Command(
                    resume={"approved": approval}
                )
            else:
                graph_input = self._initial_state(
                    question,
                    allowed_record_ids,
                    resolved_thread_id,
                )

            awaiting_approval = False
            async for mode, data in graph.astream(
                graph_input,
                config,
                stream_mode=["updates", "custom"],
            ):
                if mode != "custom":
                    continue
                kind = data.get("kind")
                value = data.get("value")
                if kind == "graph":
                    event = AgentGraphEvent.model_validate(value)
                    if (
                        event.status == "awaiting_approval"
                        and not resume_from_interrupt
                    ):
                        awaiting_approval = True
                    yield MultiAgentStreamEvent("graph", event)
                elif kind == "approval":
                    yield MultiAgentStreamEvent(
                        "approval",
                        AgentApprovalRequest.model_validate(value),
                    )

            snapshot = await graph.aget_state(config)
            values = snapshot.values
            if awaiting_approval:
                yield MultiAgentStreamEvent(
                    "done",
                    AgentResponse(
                        answer="Approval required before the external write.",
                        found=False,
                        status="awaiting_approval",
                    ),
                )
                return

            response = values.get("response")
            if response is None:
                raise RuntimeError("Supervisor graph ended without a response")
            yield MultiAgentStreamEvent(
                "done",
                AgentResponse.model_validate(response),
            )

    def _build_graph(self, saver: AsyncSqliteSaver) -> Any:
        builder = StateGraph(MultiAgentState)
        builder.add_node("supervisor", self._supervisor)
        builder.add_node("researcher", self._researcher)
        builder.add_node("resolver", self._resolver)
        builder.add_node("writer", self._writer)
        builder.add_node("approval_gate", self._approval_gate)
        builder.add_node("external_write", self._external_write)
        builder.add_node("finalize", self._finalize)

        builder.add_edge(START, "supervisor")
        builder.add_conditional_edges(
            "supervisor",
            self._route_supervisor,
            {
                "researcher": "researcher",
                "resolver": "resolver",
                "writer": "writer",
                "approval_gate": "approval_gate",
                "finalize": "finalize",
            },
        )
        builder.add_edge("researcher", "supervisor")
        builder.add_edge("resolver", "supervisor")
        builder.add_edge("writer", "finalize")
        builder.add_conditional_edges(
            "approval_gate",
            self._route_approval,
            {"external_write": "external_write", "finalize": "finalize"},
        )
        builder.add_edge("external_write", "writer")
        builder.add_edge("finalize", END)
        return builder.compile(checkpointer=saver)

    @staticmethod
    def _initial_state(
        question: str,
        allowed_record_ids: set[str] | None,
        thread_id: str,
    ) -> MultiAgentState:
        return {
            "question": question,
            "allowed_record_ids": (
                sorted(allowed_record_ids)
                if allowed_record_ids is not None
                else None
            ),
            "thread_id": thread_id,
            "completed_roles": [],
            "route": "researcher",
            "research": "",
            "resolution": "",
            "pending_write": None,
            "approval": None,
            "write_result": "",
            "draft": "",
            "step": 0,
            "status": "running",
            "response": None,
        }

    async def _supervisor(self, state: MultiAgentState) -> dict[str, Any]:
        step = state["step"] + 1
        completed = state["completed_roles"]
        if "researcher" not in completed:
            route = "researcher"
        elif "resolver" not in completed:
            route = "resolver"
        elif "writer" in completed:
            route = "finalize"
        elif state["pending_write"] is not None:
            route = "approval_gate"
        else:
            route = "writer"

        self._emit_graph(
            "supervisor",
            "completed",
            step,
            f"Routed work to {route}.",
        )
        return {"step": step, "route": route}

    @staticmethod
    def _route_supervisor(state: MultiAgentState) -> str:
        return state["route"]

    async def _researcher(self, state: MultiAgentState) -> dict[str, Any]:
        self._emit_graph(
            "researcher",
            "started",
            state["step"],
            "Searching the Atlas knowledge base.",
        )
        try:
            if self.mcp_client is not None:
                research = sanitize_untrusted_text(
                    await self.mcp_client.call_tool(
                        "knowledge_search",
                        {
                            "query": state["question"],
                            "allowed_record_ids": state["allowed_record_ids"],
                        },
                    )
                )
            else:
                hits, _ = await self.rag_engine.retrieve(
                    state["question"],
                    allowed_record_ids=(
                        set(state["allowed_record_ids"])
                        if state["allowed_record_ids"] is not None
                        else None
                    ),
                )
                research = sanitize_untrusted_text(
                    self.rag_engine._format_context(hits)
                    if hits
                    else "No knowledge-base results found."
                )
        except Exception as exc:
            research = f"Research failed: {exc}"
        self._emit_graph(
            "researcher",
            "completed",
            state["step"],
            "Research evidence was recorded.",
        )
        return {
            "research": research,
            "completed_roles": [*state["completed_roles"], "researcher"],
        }

    async def _resolver(self, state: MultiAgentState) -> dict[str, Any]:
        self._emit_graph(
            "resolver",
            "started",
            state["step"],
            "Resolving ticket context and external-write needs.",
        )
        if self.mcp_client is not None:
            resolution = sanitize_untrusted_text(
                await self.mcp_client.call_tool(
                    "ticket_lookup",
                    {
                        "query": state["question"],
                        "allowed_record_ids": state["allowed_record_ids"],
                    },
                )
            )
        else:
            resolution = sanitize_untrusted_text(
                self._ticket_lookup(state["question"])
            )
        pending_write = self._external_write_request(state["question"])
        self._emit_graph(
            "resolver",
            "completed",
            state["step"],
            "Ticket context resolved.",
        )
        return {
            "resolution": resolution,
            "pending_write": pending_write,
            "completed_roles": [*state["completed_roles"], "resolver"],
        }

    async def _writer(self, state: MultiAgentState) -> dict[str, Any]:
        self._emit_graph(
            "writer",
            "started",
            state["step"],
            "Writing the final response.",
        )
        prompt = (
            f"Question:\n{state['question']}\n\n"
            f"Research:\n{state['research']}\n\n"
            f"Resolution:\n{state['resolution']}\n\n"
            f"External write result:\n{state['write_result'] or 'None'}"
        )
        try:
            reply = await self.provider.generate(
                system_prompt=WRITER_SYSTEM_PROMPT,
                user_prompt=prompt,
                max_tokens=500,
            )
            draft = reply.content.strip()
        except Exception:
            draft = (
                f"{state['research']}\n\n"
                f"{state['resolution']}"
            ).strip()
        self._emit_graph(
            "writer",
            "completed",
            state["step"],
            "The final response was written.",
        )
        return {
            "draft": draft,
            "completed_roles": [*state["completed_roles"], "writer"],
        }

    async def _approval_gate(self, state: MultiAgentState) -> dict[str, Any]:
        pending = state["pending_write"]
        if pending is None:
            return {"status": "running", "approval": True}
        request = AgentApprovalRequest(
            thread_id=state["thread_id"],
            action=pending["action"],
            target=pending["target"],
            summary=pending["summary"],
            reason=pending["reason"],
            payload=pending["payload"],
        )
        self._emit_graph(
            "approval_gate",
            "awaiting_approval",
            state["step"],
            "Human approval is required before the external write.",
        )
        get_stream_writer()(
            {"kind": "approval", "value": request.model_dump()}
        )
        resume = interrupt(request.model_dump())
        approved = (
            resume.get("approved")
            if isinstance(resume, dict)
            else False
        )
        status = "running" if approved else "approval_denied"
        self._emit_graph(
            "approval_gate",
            "approved" if approved else "denied",
            state["step"],
            "The external write was approved."
            if approved
            else "The external write was denied.",
        )
        return {"approval": bool(approved), "status": status}

    @staticmethod
    def _route_approval(state: MultiAgentState) -> str:
        return "external_write" if state["approval"] else "finalize"

    async def _external_write(self, state: MultiAgentState) -> dict[str, Any]:
        pending = state["pending_write"]
        if pending is None:
            return {"write_result": "No external write was requested."}
        self._emit_graph(
            "external_write",
            "started",
            state["step"],
            f"Executing approved write to {pending['target']}.",
        )
        result = self.external_write(pending)
        if inspect.isawaitable(result):
            result = await result
        self._emit_graph(
            "external_write",
            "completed",
            state["step"],
            "The approved external write completed.",
        )
        return {"write_result": str(result)}

    async def _finalize(self, state: MultiAgentState) -> dict[str, Any]:
        if state["status"] == "approval_denied":
            answer = "The proposed external write was denied."
            status = "approval_denied"
        elif state["status"] == "failed":
            answer = "The supervisor team could not complete the request."
            status = "failed"
        else:
            answer = state["draft"] or state["resolution"] or state["research"]
            status = "completed"
        response = AgentResponse(
            answer=sanitize_untrusted_text(answer),
            found=bool(answer),
            status=status,
        )
        self._emit_graph(
            "finalize",
            "completed",
            state["step"],
            f"The supervisor team finished with status {status}.",
        )
        return {"response": response.model_dump()}

    def _ticket_lookup(self, query: str) -> str:
        normalized = query.strip().lower()
        matches = [
            record
            for record in self.records_provider()
            if record.record_type == "ticket"
            and (
                record.id.lower() == normalized
                or record.id.lower().endswith(f":{normalized}")
                or normalized in record.title.lower()
                or normalized in record.content.lower()
            )
        ]
        if not matches:
            return "No matching ticket found."
        return "\n\n".join(
            f"Ticket: {record.id}\n"
            f"Title: {record.title}\n"
            f"Status: {record.metadata.get('status', 'unknown')}\n"
            f"{record.content}"
            for record in matches[:5]
        )

    @staticmethod
    def _external_write_request(question: str) -> dict[str, Any] | None:
        normalized = question.lower()
        write_words = (
            "update",
            "change",
            "close",
            "assign",
            "create",
            "send",
            "notify",
        )
        if not any(word in normalized for word in write_words):
            return None
        ticket_match = _ticket_id(normalized)
        target = ticket_match or "atlas"
        return {
            "action": "external_write",
            "target": target,
            "summary": question,
            "reason": "The Resolver proposed a consequential external write.",
            "payload": {
                "question": question,
                "target": target,
            },
        }

    @staticmethod
    def _emit_graph(
        node: Literal[
            "supervisor",
            "researcher",
            "resolver",
            "writer",
            "approval_gate",
            "external_write",
            "finalize",
        ],
        status: Literal[
            "started",
            "completed",
            "failed",
            "awaiting_approval",
            "approved",
            "denied",
        ],
        step: int,
        detail: str,
    ) -> None:
        get_stream_writer()(
            {
                "kind": "graph",
                "value": AgentGraphEvent(
                    node=node,
                    status=status,
                    step=step,
                    detail=detail,
                ).model_dump(),
            }
        )


MultiAgentEngine = SupervisorAgentEngine


def _ticket_id(question: str) -> str | None:
    match = __import__("re").search(r"\b(?:ticket[:\s-]*)?(\d{3,})\b", question)
    if match is None:
        return None
    return f"ticket:{match.group(1)}"


WRITER_SYSTEM_PROMPT = """You are the Atlas Writer specialist.

Use only the provided research and resolution evidence.
Write a concise, grounded final response. Never invent external writes.
"""
