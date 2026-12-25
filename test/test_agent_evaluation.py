from __future__ import annotations

import json
from pathlib import Path

import pytest

from atlas_project_ai.agent import AgentConfig, AgentEngine
from atlas_project_ai.ingest.schemas import CorpusRecord
from atlas_project_ai.llm.client import ModelReply
from atlas_project_ai.rag import RetrievalHit

CASES_PATH = Path(__file__).parents[1] / "evaluation" / "agent_trajectory_cases.json"


class ReplayProvider:
    def __init__(self, trajectory: list[dict[str, str]], answer: str) -> None:
        decisions = [
            {
                "thought": f"Execute {step['action']}.",
                "action": step["action"],
                "action_input": step["input"],
                "answer": "",
            }
            for step in trajectory
        ]
        decisions.append(
            {
                "thought": "Return the grounded result.",
                "action": "final",
                "action_input": "",
                "answer": answer,
            }
        )
        self.responses = [json.dumps(decision) for decision in decisions]

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int,
    ) -> ModelReply:
        return ModelReply(
            content=self.responses.pop(0),
            prompt_tokens=8,
            completion_tokens=5,
            model="trajectory-replay",
        )


class ReplayRAG:
    async def retrieve(
        self,
        question: str,
        *,
        allowed_record_ids: set[str] | None = None,
    ) -> tuple[list[RetrievalHit], str]:
        return [
            RetrievalHit(
                id="remote-work-1",
                document="Remote work is allowed for Atlas employees.",
                metadata={
                    "record_id": "md:remote_work",
                    "title": "Remote Work Policy",
                    "source": "evaluation",
                    "record_type": "document",
                    "chunk_index": 0,
                },
                distance=0.1,
            )
        ], question

    @staticmethod
    def _format_context(hits: list[RetrievalHit]) -> str:
        return "[1] Remote work is allowed for Atlas employees."


def load_cases() -> list[dict[str, object]]:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    assert isinstance(cases, list)
    assert len(cases) >= 30
    return cases


def ticket_record() -> CorpusRecord:
    return CorpusRecord(
        id="ticket:1001",
        record_type="ticket",
        title="Login failure",
        content="A user cannot log in after resetting a password.",
        source="evaluation",
        metadata={"status": "open", "priority": "high"},
    )


@pytest.mark.parametrize("case", load_cases(), ids=lambda case: case["id"])
@pytest.mark.asyncio
async def test_agent_trajectory_replay(case: dict[str, object]) -> None:
    trajectory = case["trajectory"]
    assert isinstance(trajectory, list)
    answer = str(case["answer"])
    provider = ReplayProvider(trajectory, answer)
    engine = AgentEngine(
        provider=provider,  # type: ignore[arg-type]
        rag_engine=ReplayRAG(),  # type: ignore[arg-type]
        records_provider=lambda: [ticket_record()],
        config=AgentConfig(checkpoint_db_path=":memory:"),
    )

    response = await engine.run(str(case["question"]))

    assert response.status == "completed"
    assert response.answer == answer
    assert [decision.action for decision in response.decision_log] == [
        *(str(step["action"]) for step in trajectory),
        "final",
    ]
    for decision, step in zip(response.decision_log, trajectory, strict=False):
        assert str(step["observation_contains"]).lower() in (
            decision.observation.lower()
        )
