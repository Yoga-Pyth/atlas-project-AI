"""A bounded, framework-free ReAct agent for Atlas Copilot."""

from __future__ import annotations

import ast
import asyncio
import json
import operator
import re
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Literal

import httpx

from atlas_project_ai.api.schemas import (
    AgentDecision,
    AgentResponse,
    SourceCitation,
)
from atlas_project_ai.ingest.schemas import CorpusRecord
from atlas_project_ai.llm.client import LLMProvider
from atlas_project_ai.rag import RAGEngine, RetrievalHit

AgentStatus = Literal["completed", "budget_exhausted", "failed"]


@dataclass(frozen=True)
class AgentStreamEvent:
    kind: Literal["trace", "done"]
    value: AgentDecision | AgentResponse


@dataclass(frozen=True)
class AgentConfig:
    max_steps: int = 6
    max_total_tokens: int = 4_000
    max_cost_usd: float = 0.02
    cost_per_1k_tokens_usd: float = 0.001

    def __post_init__(self) -> None:
        if self.max_steps < 1:
            raise ValueError("max_steps must be at least 1")
        if self.max_total_tokens < 1:
            raise ValueError("max_total_tokens must be at least 1")
        if self.max_cost_usd < 0:
            raise ValueError("max_cost_usd cannot be negative")
        if self.cost_per_1k_tokens_usd < 0:
            raise ValueError("cost_per_1k_tokens_usd cannot be negative")


class AgentEngine:
    """Run a bounded ReAct loop using explicit tools and a decision log."""

    def __init__(
        self,
        provider: LLMProvider,
        rag_engine: RAGEngine,
        records_provider: Callable[[], list[CorpusRecord]],
        *,
        config: AgentConfig | None = None,
    ) -> None:
        self.provider = provider
        self.rag_engine = rag_engine
        self.records_provider = records_provider
        self.config = config or AgentConfig()

    async def run(
        self,
        question: str,
        *,
        allowed_record_ids: set[str] | None = None,
    ) -> AgentResponse:
        response: AgentResponse | None = None
        async for event in self.stream(
            question,
            allowed_record_ids=allowed_record_ids,
        ):
            if event.kind == "done":
                if isinstance(event.value, AgentResponse):
                    response = event.value
        if response is None:
            raise RuntimeError("Agent stream ended without a response")
        return response

    async def stream(
        self,
        question: str,
        *,
        allowed_record_ids: set[str] | None = None,
    ) -> AsyncIterator[AgentStreamEvent]:
        decisions: list[AgentDecision] = []
        seen_actions: set[tuple[str, str]] = set()
        total_tokens = 0
        estimated_cost = 0.0
        knowledge_hits: list[RetrievalHit] = []

        for step in range(1, self.config.max_steps + 1):
            prompt = self._prompt(question, decisions)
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
                decisions.append(decision)
                yield AgentStreamEvent("trace", decision)
                yield AgentStreamEvent(
                    "done",
                    self._response(
                        "I couldn't complete the request because the model failed.",
                        decisions,
                        "failed",
                    ),
                )
                return

            step_tokens = reply.prompt_tokens + reply.completion_tokens
            total_tokens += step_tokens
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
                decisions.append(decision)
                yield AgentStreamEvent("trace", decision)
                yield AgentStreamEvent(
                    "done",
                    self._response(
                        "I couldn't complete the request because the model "
                        "returned an invalid decision.",
                        decisions,
                        "failed",
                    ),
                )
                return

            if (
                total_tokens > self.config.max_total_tokens
                or estimated_cost > self.config.max_cost_usd
            ):
                decision = decision.model_copy(
                    update={
                        "termination_reason": "cost_guard_exceeded",
                    }
                )
                decisions.append(decision)
                yield AgentStreamEvent("trace", decision)
                yield AgentStreamEvent(
                    "done",
                    self._response(
                        "I stopped because the agent's token or cost guard "
                        "was exceeded.",
                        decisions,
                        "budget_exhausted",
                    ),
                )
                return

            if decision.action == "final":
                answer = decision.answer or decision.action_input
                if not answer:
                    decision = decision.model_copy(
                        update={
                            "observation": "Final action omitted an answer.",
                            "termination_reason": "invalid_model_output",
                        }
                    )
                    decisions.append(decision)
                    yield AgentStreamEvent("trace", decision)
                    yield AgentStreamEvent(
                        "done",
                        self._response(
                            "I couldn't complete the request because the final "
                            "decision omitted an answer.",
                            decisions,
                            "failed",
                        ),
                    )
                    return
                decision = decision.model_copy(
                    update={"termination_reason": "final_answer"}
                )
                decisions.append(decision)
                yield AgentStreamEvent("trace", decision)
                sources = self._sources(answer, knowledge_hits)
                yield AgentStreamEvent(
                    "done",
                    AgentResponse(
                        answer=answer,
                        found=bool(answer),
                        sources=sources,
                        decision_log=decisions,
                        status="completed",
                    ),
                )
                return

            action_key = (decision.action, decision.action_input)
            if action_key in seen_actions:
                decision = decision.model_copy(
                    update={
                        "observation": "Repeated action stopped.",
                        "termination_reason": "repeated_action",
                    }
                )
                decisions.append(decision)
                yield AgentStreamEvent("trace", decision)
                yield AgentStreamEvent(
                    "done",
                    self._response(
                        "I stopped because the agent repeated the same action.",
                        decisions,
                        "budget_exhausted",
                    ),
                )
                return
            seen_actions.add(action_key)

            observation, knowledge_hits = await self._execute_tool(
                decision.action,
                decision.action_input,
                allowed_record_ids,
                knowledge_hits,
            )
            if step == self.config.max_steps:
                termination_reason = "step_budget_exhausted"
            else:
                termination_reason = None
            decision = decision.model_copy(
                update={
                    "observation": observation,
                    "termination_reason": termination_reason,
                }
            )
            decisions.append(decision)
            yield AgentStreamEvent("trace", decision)

            if termination_reason:
                yield AgentStreamEvent(
                    "done",
                    self._response(
                        "I reached the step budget before producing a final answer.",
                        decisions,
                        "budget_exhausted",
                    ),
                )
                return

        raise RuntimeError("Agent loop ended without a response")

    async def _execute_tool(
        self,
        action: str,
        action_input: str,
        allowed_record_ids: set[str] | None,
        knowledge_hits: list[RetrievalHit],
    ) -> tuple[str, list[RetrievalHit]]:
        try:
            if action == "knowledge_search":
                hits, _ = await self.rag_engine.retrieve(
                    action_input,
                    allowed_record_ids=allowed_record_ids,
                )
                if not hits:
                    return "No knowledge-base results found.", knowledge_hits
                return self.rag_engine._format_context(hits), hits
            if action == "ticket_lookup":
                return (
                    self._ticket_lookup(action_input, allowed_record_ids),
                    knowledge_hits,
                )
            if action == "calculator":
                return str(self._calculate(action_input)), knowledge_hits
            return f"Unknown tool: {action}", knowledge_hits
        except (
            asyncio.TimeoutError,
            httpx.HTTPError,
            KeyError,
            OSError,
            RuntimeError,
            ValueError,
        ) as exc:
            return f"Tool error: {exc}", knowledge_hits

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
    def _response(
        answer: str,
        decisions: list[AgentDecision],
        status: AgentStatus,
    ) -> AgentResponse:
        return AgentResponse(
            answer=answer,
            found=False,
            sources=[],
            decision_log=decisions,
            status=status,
        )


AGENT_SYSTEM_PROMPT = """You are Atlas Agent v1.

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
