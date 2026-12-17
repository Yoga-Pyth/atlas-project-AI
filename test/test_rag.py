"""Focused tests for chunking, retrieval filtering, and citations."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from atlas_project_ai.api.main import app, service
from atlas_project_ai.ingest.schemas import CorpusRecord
from atlas_project_ai.llm.client import ModelReply
from atlas_project_ai.rag import (
    NO_ANSWER,
    ChromaCorpusStore,
    Chunker,
    RAGEngine,
    RetrievalHit,
)


class FakeEmbeddingFunction:
    @staticmethod
    def name() -> str:
        return "fake"

    def get_config(self) -> dict[str, Any]:
        return {}

    def is_legacy(self) -> bool:
        return False

    def default_space(self) -> str:
        return "cosine"

    def supported_spaces(self) -> list[str]:
        return ["cosine"]

    @staticmethod
    def build_from_config(config: dict[str, Any]) -> "FakeEmbeddingFunction":
        return FakeEmbeddingFunction()

    def __call__(self, input: list[str]) -> list[list[float]]:
        return [
            [
                float(sum(ord(char) for char in text) % 11),
                float(len(text) % 7),
                1.0,
            ]
            for text in input
        ]

    def embed_query(self, input: list[str]) -> list[list[float]]:
        return self(input)


class FakeProvider:
    def __init__(self, answer: str) -> None:
        self.answer = answer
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
            content=self.answer,
            prompt_tokens=10,
            completion_tokens=10,
            model="fake",
        )


class FakeStore:
    def __init__(self, hits: list[RetrievalHit]) -> None:
        self.hits = hits

    def replace(self, chunks: list[Any]) -> None:
        pass

    def search(
        self,
        query: str,
        *,
        limit: int,
        record_type: str | None,
        source: str | None,
    ) -> list[RetrievalHit]:
        return self.hits


def record(
    record_id: str = "doc-1",
    *,
    record_type: str = "document",
) -> CorpusRecord:
    return CorpusRecord(
        id=record_id,
        record_type=record_type,
        title="Remote Work Policy",
        content="Remote work is allowed for eligible teams.",
        source="data/markdown/policy.md",
        metadata={"url": "https://example.test/policy"},
    )


def hit() -> RetrievalHit:
    return RetrievalHit(
        id="chunk-1",
        document="Remote Work Policy\n\nRemote work is allowed.",
        metadata={
            "record_id": "doc-1",
            "title": "Remote Work Policy",
            "source": "data/markdown/policy.md",
            "record_type": "document",
            "chunk_index": 0,
            "url": "https://example.test/policy",
        },
        distance=0.1,
    )


def test_chunker_keeps_title_and_splits_long_content() -> None:
    content = (
        "# Eligibility\n\n"
        + ("Eligible employees may work remotely. " * 80)
        + "\n\n# Security\n\n"
        + ("Use approved devices and a VPN. " * 80)
    )
    chunks = Chunker(max_chars=500, overlap_chars=80).chunk_record(
        record()
        .model_copy(update={"content": content})
    )

    assert len(chunks) > 2
    assert all(chunk.document.startswith("Remote Work Policy\n\n") for chunk in chunks)
    assert any("# Security" in chunk.document for chunk in chunks)


@pytest.mark.asyncio
async def test_rag_answer_returns_citation_and_source() -> None:
    provider = FakeProvider("Remote work is allowed [1].")
    engine = RAGEngine(FakeStore([hit()]), provider)  # type: ignore[arg-type]

    response = await engine.ask("Is remote work allowed?")

    assert response.found is True
    assert response.sources[0].number == 1
    assert response.sources[0].url == "https://example.test/policy"


@pytest.mark.asyncio
async def test_rag_refuses_invalid_citation() -> None:
    provider = FakeProvider("The answer is [99].")
    engine = RAGEngine(FakeStore([hit()]), provider)  # type: ignore[arg-type]

    response = await engine.ask("Is remote work allowed?")

    assert response.found is False
    assert response.answer == NO_ANSWER
    assert response.sources == []


@pytest.mark.asyncio
async def test_rag_no_answer_without_relevant_hits() -> None:
    provider = FakeProvider("This should not be generated.")
    engine = RAGEngine(FakeStore([]), provider)  # type: ignore[arg-type]

    response = await engine.ask("What is the launch date?")

    assert response.found is False
    assert provider.calls == 0


def test_chroma_metadata_filter_is_applied(tmp_path: Path) -> None:
    store = ChromaCorpusStore(
        tmp_path,
        embedding_function=FakeEmbeddingFunction(),
    )
    chunks = [
        Chunker().chunk_record(record(record_id="ticket-1", record_type="ticket")),
        Chunker().chunk_record(record(record_id="doc-1", record_type="document")),
    ]
    store.replace([chunk for group in chunks for chunk in group])

    hits = store.search(
        "Remote work is allowed",
        limit=4,
        record_type="ticket",
    )

    assert hits
    assert all(hit.metadata["record_type"] == "ticket" for hit in hits)


def test_ask_endpoint_returns_grounded_response(monkeypatch) -> None:
    class FakeRAG:
        def index(self, records: list[CorpusRecord]) -> None:
            assert records

        async def ask(
            self,
            question: str,
            *,
            record_type: str | None,
            source: str | None,
        ) -> Any:
            return {
                "answer": "Remote work is allowed [1].",
                "found": True,
                "sources": [],
            }

    monkeypatch.setenv("ATLAS_AUTH_TOKEN", "test-atlas-token")
    monkeypatch.setattr(service, "documents", [record()])
    with TestClient(app) as client:
        app.state.rag_engine = FakeRAG()
        response = client.post(
            "/ask",
            headers={"Authorization": "Bearer test-atlas-token"},
            json={"question": "Is remote work allowed?"},
        )

    assert response.status_code == 200
    assert response.json()["found"] is True
