"""A bounded, checkpointed LangGraph ReAct agent for Atlas Copilot."""

from __future__ import annotations

import ast
import asyncio
import json
import operator
import re
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, TypedDict
from uuid import uuid4

import httpx
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from atlas_project_ai.api.schemas import (
    AgentDecision,
    AgentGraphEvent,
    AgentResponse,
    SourceCitation,
)
from atlas_project_ai.guardrails import sanitize_untrusted_text
from atlas_project_ai.ingest.schemas import CorpusRecord
from atlas_project_ai.llm.client import LLMProvider
from atlas_project_ai.rag import RAGEngine, RetrievalHit

AgentStatus = Literal["completed", "budget_exhausted", "failed", "interrupted"]
AgentRunStatus = Literal["running", "completed", "budget_exhausted", "failed"]


@dataclass(frozen=True)
class AgentStreamEvent:
    kind: Literal["trace", "graph", "done"]
    value: AgentDecision | AgentGraphEvent | AgentResponse


@dataclass(frozen=True)
class AgentConfig:
    max_steps: int = 6
    max_total_tokens: int = 4_000
    max_cost_usd: float = 0.02
    cost_per_1k_tokens_usd: float = 0.001
    max_tool_retries: int = 1
    checkpoint_db_path: str = "data/agent_checkpoints.sqlite"

    def __post_init__(self) -> None:
        if self.max_steps < 1:
            raise ValueError("max_steps must be at least 1")
        if self.max_total_tokens < 1:
            raise ValueError("max_total_tokens must be at least 1")
        if self.max_cost_usd < 0:
            raise ValueError("max_cost_usd cannot be negative")
        if self.cost_per_1k_tokens_usd < 0:
            raise ValueError("cost_per_1k_tokens_usd cannot be negative")
        if self.max_tool_retries < 0:
            raise ValueError("max_tool_retries cannot be negative")
        if not self.checkpoint_db_path.strip():
            raise ValueError("checkpoint_db_path cannot be empty")


class AgentState(TypedDict):
    question: str
    allowed_record_ids: list[str] | None
    step: int
    decisions: list[dict[str, Any]]
    current_decision: dict[str, Any] | None
    seen_actions: list[str]
    total_tokens: int
    estimated_cost: float
    knowledge_hits: list[dict[str, Any]]
    tool_error: bool
    tool_retries: int
    interrupt_requested: bool
    status: AgentRunStatus
    answer: str
    response: dict[str, Any] | None


class AgentEngine:
    """Run a bounded LangGraph ReAct agent with SQLite checkpoints."""

    def __init__(
        self,
        provider: LLMProvider,
        rag_engine: RAGEngine,
        records_provider: Callable[[], list[CorpusRecord]],
        *,
        config: AgentConfig | None = None,
        mcp_client: Any | None = None,
    ) -> None:
        self.provider = provider
        self.rag_engine = rag_engine
        self.records_provider = records_provider
        self.config = config or AgentConfig()
        self.mcp_client = mcp_client

    async def run(
        self,
        question: str,
        *,
        allowed_record_ids: set[str] | None = None,
        thread_id: str | None = None,
        resume_from_checkpoint: bool = False,
        resume_from_interrupt: bool = False,
        interrupt_before_tool: bool = False,
    ) -> AgentResponse:
        response: AgentResponse | None = None
        async for event in self.stream(
            question,
            allowed_record_ids=allowed_record_ids,
            thread_id=thread_id,
            resume_from_checkpoint=resume_from_checkpoint,
            resume_from_interrupt=resume_from_interrupt,
            interrupt_before_tool=interrupt_before_tool,
        ):
            if event.kind == "done" and isinstance(event.value, AgentResponse):
                response = event.value
        if response is None:
            raise RuntimeError("Agent stream ended without a response")
        return response

    async def stream(
        self,
        question: str,
        *,
        allowed_record_ids: set[str] | None = None,
        thread_id: str | None = None,
        resume_from_checkpoint: bool = False,
        resume_from_interrupt: bool = False,
        interrupt_before_tool: bool = False,
    ) -> AsyncIterator[AgentStreamEvent]:
        if resume_from_checkpoint and resume_from_interrupt:
            raise ValueError(
                "Choose checkpoint resume or interrupt resume, not both."
            )
        if (
            resume_from_checkpoint or resume_from_interrupt
        ) and not thread_id:
            raise ValueError("A thread ID is required to resume an agent run.")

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
                graph_input = Command(resume=True)
            else:
                graph_input = self._initial_state(
                    question,
                    allowed_record_ids,
                    interrupt_before_tool,
                )

            interrupted = False
            async for mode, data in graph.astream(
                graph_input,
                config,
                stream_mode=["updates", "custom"],
            ):
                if mode != "custom":
                    continue
                kind = data.get("kind")
                value = data.get("value")
                if kind == "trace":
                    yield AgentStreamEvent(
                        "trace",
                        AgentDecision.model_validate(value),
                    )
                elif kind == "graph":
                    event = AgentGraphEvent.model_validate(value)
                    if (
                        event.status == "interrupted"
                        and not resume_from_interrupt
                    ):
                        interrupted = True
                    yield AgentStreamEvent("graph", event)

            snapshot = await graph.aget_state(config)
            values = snapshot.values
            if interrupted:
                yield AgentStreamEvent(
                    "done",
                    AgentResponse(
                        answer="Run interrupted. Resume from checkpoint.",
                        found=False,
                        decision_log=self._decision_log(
                            values.get("decisions", [])
                        ),
                        status="interrupted",
                    ),
                )
                return

            response = values.get("response")
            if response is None:
                raise RuntimeError("Agent graph ended without a response")
            yield AgentStreamEvent(
                "done",
                AgentResponse.model_validate(response),
            )

    def _build_graph(self, saver: AsyncSqliteSaver) -> Any:
        builder = StateGraph(AgentState)
        builder.add_node("decide", self._decide)
        builder.add_node("execute_tool", self._execute_tool_node)
        builder.add_node("retry_tool", self._retry_tool)
        builder.add_node("finalize", self._finalize)
        builder.add_edge(START, "decide")
        builder.add_conditional_edges(
            "decide",
            self._route_decision,
            {"execute_tool": "execute_tool", "finalize": "finalize"},
        )
        builder.add_conditional_edges(
            "execute_tool",
            self._route_after_tool,
            {
                "retry_tool": "retry_tool",
                "decide": "decide",
                "finalize": "finalize",
            },
        )
        builder.add_edge("retry_tool", "execute_tool")
        builder.add_edge("finalize", END)
        return builder.compile(checkpointer=saver)

    def _initial_state(
        self,
        question: str,
        allowed_record_ids: set[str] | None,
        interrupt_before_tool: bool,
    ) -> AgentState:
        return {
            "question": question,
            "allowed_record_ids": (
                sorted(allowed_record_ids)
                if allowed_record_ids is not None
                else None
            ),
            "step": 0,
            "decisions": [],
            "current_decision": None,
            "seen_actions": [],
            "total_tokens": 0,
            "estimated_cost": 0.0,
            "knowledge_hits": [],
            "tool_error": False,
            "tool_retries": 0,
            "interrupt_requested": interrupt_before_tool,
            "status": "running",
            "answer": "",
            "response": None,
        }

    async def _decide(self, state: AgentState) -> dict[str, Any]:
        step = state["step"] + 1
        self._emit_graph(
            "decide",
            "started",
            step,
            "Requesting the next agent decision.",
        )
        prompt = self._prompt(
            state["question"],
            self._decision_log(state["decisions"]),
        )
        try:
            reply = await self.provider.generate(
                system_prompt=AGENT_SYSTEM_PROMPT,
                user_prompt=prompt,
                max_tokens=500,
            )
        except (
            asyncio.TimeoutError,
            httpx.HTTPError,
            KeyError,
            OSError,
            RuntimeError,
            ValueError,
        ) as exc:
            decision = AgentDecision(
                step=step,
                thought="The model request failed.",
                action="error",
                action_input="",
                observation=f"Model error: {exc}",
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                estimated_cost_usd=0.0,
                termination_reason="model_error",
            )
            return self._failed_decision_state(
                state,
                decision,
                step,
                "Model request failed.",
            )

        step_tokens = reply.prompt_tokens + reply.completion_tokens
        total_tokens = state["total_tokens"] + step_tokens
        estimated_cost = (
            total_tokens / 1_000 * self.config.cost_per_1k_tokens_usd
        )
        try:
            decision = self._parse_decision(
                reply.content,
                step=step,
                prompt_tokens=reply.prompt_tokens,
                completion_tokens=reply.completion_tokens,
                total_tokens=step_tokens,
                estimated_cost_usd=estimated_cost,
            )
        except ValueError as exc:
            decision = AgentDecision(
                step=step,
                thought="The model returned invalid decision JSON.",
                action="error",
                action_input="",
                observation=str(exc),
                prompt_tokens=reply.prompt_tokens,
                completion_tokens=reply.completion_tokens,
                total_tokens=step_tokens,
                estimated_cost_usd=estimated_cost,
                termination_reason="invalid_model_output",
            )
            return self._failed_decision_state(
                state,
                decision,
                step,
                "The model returned invalid decision JSON.",
            )

        if (
            total_tokens > self.config.max_total_tokens
            or estimated_cost > self.config.max_cost_usd
        ):
            decision = decision.model_copy(
                update={"termination_reason": "cost_guard_exceeded"}
            )
            return self._budget_decision_state(
                state,
                decision,
                step,
                total_tokens,
                estimated_cost,
            )

        if decision.action == "final":
            answer = sanitize_untrusted_text(
                decision.answer or decision.action_input
            )
            if not answer:
                decision = decision.model_copy(
                    update={
                        "observation": "Final action omitted an answer.",
                        "termination_reason": "invalid_model_output",
                    }
                )
                return self._failed_decision_state(
                    state,
                    decision,
                    step,
                    "The final decision omitted an answer.",
                )
            decision = decision.model_copy(
                update={
                    "answer": answer,
                    "termination_reason": "final_answer",
                }
            )
            return self._completed_decision_state(
                state,
                decision,
                step,
                total_tokens,
                estimated_cost,
                answer,
            )

        action_key = json.dumps(
            [decision.action, decision.action_input],
            separators=(",", ":"),
        )
        if action_key in state["seen_actions"]:
            decision = decision.model_copy(
                update={
                    "observation": "Repeated action stopped.",
                    "termination_reason": "repeated_action",
                }
            )
            return self._budget_decision_state(
                state,
                decision,
                step,
                total_tokens,
                estimated_cost,
            )

        self._emit_trace(decision)
        self._emit_graph(
            "decide",
            "completed",
            step,
            f"Selected {decision.action}.",
        )
        return {
            "step": step,
            "current_decision": decision.model_dump(),
            "seen_actions": [*state["seen_actions"], action_key],
            "total_tokens": total_tokens,
            "estimated_cost": estimated_cost,
            "tool_error": False,
            "tool_retries": 0,
            "status": "running",
        }

    def _failed_decision_state(
        self,
        state: AgentState,
        decision: AgentDecision,
        step: int,
        detail: str,
    ) -> dict[str, Any]:
        self._emit_trace(decision)
        self._emit_graph("decide", "failed", step, detail)
        return {
            "step": step,
            "decisions": [*state["decisions"], decision.model_dump()],
            "current_decision": decision.model_dump(),
            "status": "failed",
        }

    def _budget_decision_state(
        self,
        state: AgentState,
        decision: AgentDecision,
        step: int,
        total_tokens: int,
        estimated_cost: float,
    ) -> dict[str, Any]:
        self._emit_trace(decision)
        self._emit_graph(
            "decide",
            "completed",
            step,
            "The agent budget guard stopped the run.",
        )
        return {
            "step": step,
            "decisions": [*state["decisions"], decision.model_dump()],
            "current_decision": decision.model_dump(),
            "total_tokens": total_tokens,
            "estimated_cost": estimated_cost,
            "status": "budget_exhausted",
        }

    def _completed_decision_state(
        self,
        state: AgentState,
        decision: AgentDecision,
        step: int,
        total_tokens: int,
        estimated_cost: float,
        answer: str,
    ) -> dict[str, Any]:
        self._emit_trace(decision)
        self._emit_graph(
            "decide",
            "completed",
            step,
            "The agent selected a final answer.",
        )
        return {
            "step": step,
            "decisions": [*state["decisions"], decision.model_dump()],
            "current_decision": decision.model_dump(),
            "total_tokens": total_tokens,
            "estimated_cost": estimated_cost,
            "status": "completed",
            "answer": answer,
        }

    @staticmethod
    def _route_decision(state: AgentState) -> Literal[
        "execute_tool",
        "finalize",
    ]:
        if state["status"] != "running":
            return "finalize"
        return "execute_tool"

    async def _execute_tool_node(self, state: AgentState) -> dict[str, Any]:
        step = state["step"]
        current = state["current_decision"]
        if current is None:
            raise RuntimeError("Tool node has no current decision")
        decision = AgentDecision.model_validate(current)

        self._emit_graph(
            "execute_tool",
            "started",
            step,
            f"Executing {decision.action}.",
        )
        if state["interrupt_requested"]:
            self._emit_graph(
                "execute_tool",
                "interrupted",
                step,
                "The run paused before tool execution.",
            )
            resume = interrupt("tool_execution")
            if resume is not True:
                raise RuntimeError("Invalid tool execution resume value")
            self._emit_graph(
                "execute_tool",
                "resumed",
                step,
                "The run resumed from its checkpoint.",
            )

        observation, hits, tool_error = await self._execute_tool(
            decision.action,
            decision.action_input,
            set(state["allowed_record_ids"])
            if state["allowed_record_ids"] is not None
            else None,
            self._retrieval_hits(state["knowledge_hits"]),
        )
        retry_count = state["tool_retries"]
        decision = decision.model_copy(
            update={
                "observation": observation,
                "retry_count": retry_count,
                "termination_reason": (
                    "tool_error"
                    if tool_error
                    else (
                        "step_budget_exhausted"
                        if step >= self.config.max_steps
                        else None
                    )
                ),
            }
        )
        decisions = self._replace_decision(
            state["decisions"],
            decision,
        )

        if tool_error:
            status: AgentRunStatus = "failed"
            if retry_count < self.config.max_tool_retries:
                status = "running"
            self._emit_graph(
                "execute_tool",
                "failed",
                step,
                "The tool failed; retrying." if status == "running"
                else "The tool failed after retries.",
            )
        else:
            status = (
                "budget_exhausted"
                if step >= self.config.max_steps
                else "running"
            )
            self._emit_graph(
                "execute_tool",
                "completed",
                step,
                "The tool observation was recorded.",
            )

        if not tool_error or retry_count >= self.config.max_tool_retries:
            self._emit_trace(decision)

        return {
            "decisions": decisions,
            "current_decision": decision.model_dump(),
            "knowledge_hits": (
                [self._hit_dict(hit) for hit in hits]
                if not tool_error
                else state["knowledge_hits"]
            ),
            "tool_error": tool_error,
            "interrupt_requested": False,
            "status": status,
        }

    def _route_after_tool(self, state: AgentState) -> Literal[
        "retry_tool",
        "decide",
        "finalize",
    ]:
        if state["tool_error"]:
            if state["tool_retries"] < self.config.max_tool_retries:
                return "retry_tool"
            return "finalize"
        if state["status"] != "running":
            return "finalize"
        return "decide"

    async def _retry_tool(self, state: AgentState) -> dict[str, Any]:
        retry_count = state["tool_retries"] + 1
        self._emit_graph(
            "retry_tool",
            "retrying",
            state["step"],
            f"Retrying the failed tool ({retry_count}).",
        )
        return {
            "tool_error": False,
            "tool_retries": retry_count,
            "status": "running",
        }

    async def _finalize(self, state: AgentState) -> dict[str, Any]:
        status = state["status"]
        if status == "completed":
            answer = state["answer"]
            sources = self._sources(
                answer,
                self._retrieval_hits(state["knowledge_hits"]),
            )
            found = bool(answer)
        else:
            answer = (
                "I reached the step budget before producing a final answer."
                if status == "budget_exhausted"
                else "I couldn't complete the request because the tool failed."
            )
            sources = []
            found = False
        response = AgentResponse(
            answer=answer,
            found=found,
            sources=sources,
            decision_log=self._decision_log(state["decisions"]),
            status=status,
        )
        self._emit_graph(
            "finalize",
            "completed",
            state["step"],
            f"The graph finished with status {status}.",
        )
        return {"response": response.model_dump()}

    async def _execute_tool(
        self,
        action: str,
        action_input: str,
        allowed_record_ids: set[str] | None,
        knowledge_hits: list[RetrievalHit],
    ) -> tuple[str, list[RetrievalHit], bool]:
        try:
            if action == "knowledge_search":
                if self.mcp_client is not None:
                    observation = await self.mcp_client.call_tool(
                        "knowledge_search",
                        {
                            "query": action_input,
                            "allowed_record_ids": (
                                sorted(allowed_record_ids)
                                if allowed_record_ids is not None
                                else None
                            ),
                        },
                    )
                    return observation, knowledge_hits, False
                hits, _ = await self.rag_engine.retrieve(
                    action_input,
                    allowed_record_ids=allowed_record_ids,
                )
                if not hits:
                    return "No knowledge-base results found.", knowledge_hits, False
                return (
                    sanitize_untrusted_text(
                        self.rag_engine._format_context(hits)
                    ),
                    hits,
                    False,
                )
            if action == "ticket_lookup":
                if self.mcp_client is not None:
                    observation = await self.mcp_client.call_tool(
                        "ticket_lookup",
                        {
                            "query": action_input,
                            "allowed_record_ids": (
                                sorted(allowed_record_ids)
                                if allowed_record_ids is not None
                                else None
                            ),
                        },
                    )
                    return observation, knowledge_hits, False
                return (
                    sanitize_untrusted_text(
                        self._ticket_lookup(action_input, allowed_record_ids)
                    ),
                    knowledge_hits,
                    False,
                )
            if action == "calculator":
                return str(self._calculate(action_input)), knowledge_hits, False
            return f"Unknown tool: {action}", knowledge_hits, True
        except (
            asyncio.TimeoutError,
            httpx.HTTPError,
            KeyError,
            OSError,
            RuntimeError,
            ValueError,
        ) as exc:
            return f"Tool error: {exc}", knowledge_hits, True

    def _ticket_lookup(
        self,
        query: str,
        allowed_record_ids: set[str] | None = None,
    ) -> str:
        normalized = query.strip()
        try:
            parsed = json.loads(normalized)
        except json.JSONDecodeError:
            parsed = normalized
        if isinstance(parsed, dict):
            normalized = str(
                parsed.get("ticket_id")
                or parsed.get("query")
                or ""
            )
        elif isinstance(parsed, str):
            normalized = parsed
        normalized = normalized.strip().lower()
        if not normalized:
            raise ValueError("Ticket lookup requires a ticket ID or query")

        matches = [
            record
            for record in self.records_provider()
            if record.record_type == "ticket"
            and (
                allowed_record_ids is None
                or record.id in allowed_record_ids
            )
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
            f"Priority: {record.metadata.get('priority', 'unknown')}\n"
            f"{record.content}"
            for record in matches[:5]
        )

    @staticmethod
    def _calculate(expression: str) -> float | int:
        if not expression.strip():
            raise ValueError("Calculator requires an expression")
        if len(expression) > 200:
            raise ValueError("Calculator expression is too long")
        try:
            tree = ast.parse(expression, mode="eval")
            return _evaluate_ast(tree.body)
        except (ArithmeticError, SyntaxError) as exc:
            raise ValueError("Invalid calculator expression") from exc

    @staticmethod
    def _parse_decision(
        content: str,
        *,
        step: int,
        prompt_tokens: int,
        completion_tokens: int,
        total_tokens: int,
        estimated_cost_usd: float,
    ) -> AgentDecision:
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if match is None:
            raise ValueError("Model output did not contain a JSON object")
        try:
            raw = json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise ValueError("Model output contained invalid JSON") from exc
        if not isinstance(raw, dict):
            raise ValueError("Model output JSON must be an object")

        action = raw.get("action")
        if action not in {
            "knowledge_search",
            "ticket_lookup",
            "calculator",
            "final",
        }:
            raise ValueError("Model output selected an unsupported action")

        thought = raw.get("thought")
        if not isinstance(thought, str) or not thought.strip():
            raise ValueError("Model output omitted a thought")

        action_input = raw.get("action_input", "")
        if not isinstance(action_input, str):
            action_input = json.dumps(action_input)

        answer = raw.get("answer")
        if answer is not None and not isinstance(answer, str):
            raise ValueError("Model output answer must be a string")

        return AgentDecision(
            step=step,
            thought=thought.strip(),
            action=action,
            action_input=action_input.strip(),
            observation="",
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            estimated_cost_usd=estimated_cost_usd,
            answer=answer,
        )

    @staticmethod
    def _prompt(question: str, decisions: list[AgentDecision]) -> str:
        history = "\n".join(
            f"Step {decision.step}: {decision.thought}\n"
            f"Action: {decision.action}\n"
            f"Input: {decision.action_input}\n"
            f"Observation: {decision.observation}"
            for decision in decisions
        )
        return (
            f"Question:\n{question}\n\n"
            f"Previous decisions:\n{history or 'None'}"
        )

    @staticmethod
    def _sources(
        answer: str,
        hits: list[RetrievalHit],
    ) -> list[SourceCitation]:
        citation_numbers = [
            int(value) for value in re.findall(r"\[(\d+)\]", answer)
        ]
        valid_numbers = set(range(1, len(hits) + 1))
        if not citation_numbers or any(
            number not in valid_numbers for number in citation_numbers
        ):
            return []
        sources = []
        for number in dict.fromkeys(citation_numbers):
            metadata = hits[number - 1].metadata
            sources.append(
                SourceCitation(
                    number=number,
                    id=str(metadata["record_id"]),
                    title=str(metadata["title"]),
                    source=str(metadata["source"]),
                    record_type=metadata["record_type"],
                    chunk_index=int(metadata["chunk_index"]),
                    url=metadata.get("url"),
                )
            )
        return sources

    @staticmethod
    def _emit_trace(decision: AgentDecision) -> None:
        get_stream_writer()(
            {
                "kind": "trace",
                "value": decision.model_dump(),
            }
        )

    @staticmethod
    def _emit_graph(
        node: Literal["decide", "execute_tool", "retry_tool", "finalize"],
        status: Literal[
            "started",
            "completed",
            "failed",
            "interrupted",
            "resumed",
            "retrying",
        ],
        step: int,
        detail: str,
    ) -> None:
        event = AgentGraphEvent(
            node=node,
            status=status,
            step=step,
            detail=detail,
        )
        get_stream_writer()(
            {
                "kind": "graph",
                "value": event.model_dump(),
            }
        )

    @staticmethod
    def _decision_log(decisions: list[dict[str, Any]]) -> list[AgentDecision]:
        return [
            AgentDecision.model_validate(decision)
            for decision in decisions
        ]

    @staticmethod
    def _replace_decision(
        decisions: list[dict[str, Any]],
        decision: AgentDecision,
    ) -> list[dict[str, Any]]:
        updated = [
            item
            for item in decisions
            if item["step"] != decision.step
        ]
        updated.append(decision.model_dump())
        return sorted(updated, key=lambda item: item["step"])

    @staticmethod
    def _hit_dict(hit: RetrievalHit) -> dict[str, Any]:
        return {
            "id": hit.id,
            "document": hit.document,
            "metadata": hit.metadata,
            "distance": hit.distance,
        }

    @staticmethod
    def _retrieval_hits(values: list[dict[str, Any]]) -> list[RetrievalHit]:
        return [
            RetrievalHit(
                id=value["id"],
                document=value["document"],
                metadata=value["metadata"],
                distance=value["distance"],
            )
            for value in values
        ]


AGENT_SYSTEM_PROMPT = """You are Atlas Agent v2.

Use one of these tools:
- knowledge_search: search the Atlas knowledge base
- ticket_lookup: find a ticket by ID or text
- calculator: evaluate a numeric expression
- final: return the answer

Return exactly one JSON object:
{"thought":"short decision summary",
"action":"knowledge_search|ticket_lookup|calculator|final",
"action_input":"tool input or empty",
"answer":"final answer or empty"}

Use tools when needed. Never invent a tool result. For a final answer, use
the evidence from observations and cite knowledge-base sources as [1], [2].
"""


_BINARY_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPERATORS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _evaluate_ast(node: ast.AST) -> float | int:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        value = node.value
        if abs(value) > 1_000_000_000_000:
            raise ValueError("Calculator value is too large")
        return value
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPERATORS:
        left = _evaluate_ast(node.left)
        right = _evaluate_ast(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1_000:
            raise ValueError("Calculator exponent is too large")
        return _BINARY_OPERATORS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPERATORS:
        return _UNARY_OPERATORS[type(node.op)](_evaluate_ast(node.operand))
    raise ValueError("Calculator expression contains unsupported syntax")
