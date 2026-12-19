"""Chunking, local vector storage, retrieval, and cited generation."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from collections import Counter, deque
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from chromadb import PersistentClient
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables import Runnable, RunnableLambda
from langsmith.run_helpers import (
    get_current_run_tree,
    set_run_metadata,
    traceable,
)

from atlas_project_ai.api.schemas import AskResponse, SourceCitation
from atlas_project_ai.ingest.schemas import CorpusRecord
from atlas_project_ai.llm.client import LLMProvider

NO_ANSWER = (
    "I don't have enough information in the Atlas corpus to answer that question."
)


@dataclass(frozen=True)
class Chunk:
    id: str
    document: str
    metadata: dict[str, Any]


@dataclass(frozen=True)
class RetrievalHit:
    id: str
    document: str
    metadata: dict[str, Any]
    distance: float


@dataclass(frozen=True)
class RAGConfig:
    """Feature flags for measuring each RAG v2 retrieval upgrade."""

    hybrid: bool = False
    rerank: bool = False
    rewrite: bool = False


@dataclass(frozen=True)
class RAGTrace:
    response: AskResponse
    hits: list[RetrievalHit]
    retrieval_query: str


@dataclass(frozen=True)
class RetrievalContext:
    hits: list[RetrievalHit]
    query: str
    context: str


@dataclass(frozen=True)
class RAGStreamEvent:
    kind: str
    value: str | AskResponse


class ConversationMemory:
    """Bounded per-conversation history for the RAG prompt."""

    def __init__(self, max_turns: int = 6) -> None:
        if max_turns < 1:
            raise ValueError("max_turns must be at least 1")
        self.max_turns = max_turns
        self._histories: dict[str, deque[BaseMessage]] = {}

    def history(self, conversation_id: str | None) -> list[BaseMessage]:
        if conversation_id is None:
            return []
        return list(self._histories.get(conversation_id, []))

    def add_turn(
        self,
        conversation_id: str | None,
        question: str,
        answer: str,
    ) -> None:
        if conversation_id is None:
            return
        history = self._histories.setdefault(
            conversation_id,
            deque(maxlen=self.max_turns * 2),
        )
        history.append(HumanMessage(content=question))
        history.append(AIMessage(content=answer))

    def clear(self, conversation_id: str) -> None:
        self._histories.pop(conversation_id, None)


class Chunker:
    """Split records at paragraph boundaries with bounded overlap."""

    def __init__(self, max_chars: int = 900, overlap_chars: int = 120) -> None:
        if max_chars < 200:
            raise ValueError("max_chars must be at least 200")
        if overlap_chars >= max_chars:
            raise ValueError("overlap_chars must be smaller than max_chars")
        self.max_chars = max_chars
        self.overlap_chars = overlap_chars

    def chunk_record(self, record: CorpusRecord) -> list[Chunk]:
        chunks: list[Chunk] = []
        for index, text in enumerate(self._split_text(record.content)):
            document = f"{record.title.strip()}\n\n{text.strip()}"
            metadata: dict[str, Any] = {
                "record_id": record.id,
                "title": record.title,
                "source": record.source,
                "record_type": record.record_type,
                "chunk_index": index,
            }
            url = record.metadata.get("url")
            if isinstance(url, str) and url:
                metadata["url"] = url
            chunk_id = hashlib.sha256(
                f"{record.id}:{index}:{document}".encode()
            ).hexdigest()
            chunks.append(Chunk(id=chunk_id, document=document, metadata=metadata))
        return chunks

    def chunk_records(self, records: list[CorpusRecord]) -> list[Chunk]:
        return [chunk for record in records for chunk in self.chunk_record(record)]

    def _split_text(self, text: str) -> list[str]:
        blocks = re.split(r"\n\s*\n", text.strip())
        parts: list[str] = []
        current = ""

        def emit(value: str) -> None:
            nonlocal current
            value = value.strip()
            if value:
                parts.append(value)
                current = self._overlap_tail(value)

        for block in blocks:
            block = block.strip()
            if not block:
                continue
            heading = block.startswith("#")
            if current and (
                heading or len(current) + len(block) + 2 > self.max_chars
            ):
                emit(current)
            if len(block) > self.max_chars:
                if current:
                    emit(current)
                for part in self._split_long_block(block):
                    emit(part)
                continue
            current = f"{current}\n\n{block}".strip()

        if current:
            emit(current)
        return parts

    def _split_long_block(self, block: str) -> list[str]:
        parts: list[str] = []
        remaining = block
        while len(remaining) > self.max_chars:
            cut = remaining.rfind(" ", 0, self.max_chars)
            if cut < self.max_chars // 2:
                cut = self.max_chars
            parts.append(remaining[:cut].strip())
            remaining = remaining[max(0, cut - self.overlap_chars) :].lstrip()
        if remaining:
            parts.append(remaining)
        return parts

    def _overlap_tail(self, text: str) -> str:
        if len(text) <= self.overlap_chars:
            return text
        tail = text[-self.overlap_chars :]
        first_space = tail.find(" ")
        return tail[first_space + 1 :] if first_space >= 0 else tail


class ChromaCorpusStore:
    """Persistent local Chroma collection for Atlas corpus chunks."""

    def __init__(
        self,
        persist_dir: Path,
        *,
        collection_name: str = "atlas_corpus",
        embedding_function: Any | None = None,
        max_distance: float = 0.55,
    ) -> None:
        self.client = PersistentClient(path=str(persist_dir))
        self.collection_name = collection_name
        self.embedding_function = embedding_function or DefaultEmbeddingFunction()
        self.max_distance = max_distance
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            embedding_function=self.embedding_function,
            metadata={"hnsw:space": "cosine"},
        )

    def replace(self, chunks: list[Chunk]) -> None:
        try:
            self.client.delete_collection(self.collection_name)
        except ValueError:
            pass
        self.collection = self.client.create_collection(
            name=self.collection_name,
            embedding_function=self.embedding_function,
            metadata={"hnsw:space": "cosine"},
        )
        if chunks:
            self.collection.upsert(
                ids=[chunk.id for chunk in chunks],
                documents=[chunk.document for chunk in chunks],
                metadatas=[chunk.metadata for chunk in chunks],
            )

    def search(
        self,
        query: str,
        *,
        limit: int = 4,
        record_type: str | None = None,
        source: str | None = None,
        allowed_record_ids: set[str] | None = None,
    ) -> list[RetrievalHit]:
        if allowed_record_ids is not None and not allowed_record_ids:
            return []
        where = self._where(record_type, source, allowed_record_ids)

        result = self.collection.query(
            query_texts=[query],
            n_results=max(1, limit),
            where=where,
            include=["documents", "metadatas", "distances"],
        )
        ids = result.get("ids", [[]])[0]
        documents = result.get("documents", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]
        hits: list[RetrievalHit] = []
        for chunk_id, document, metadata, distance in zip(
            ids, documents, metadatas, distances, strict=True
        ):
            if distance <= self.max_distance:
                hits.append(
                    RetrievalHit(
                        id=chunk_id,
                        document=document,
                        metadata=metadata,
                        distance=distance,
                    )
                )
        return hits

    def search_hybrid(
        self,
        query: str,
        *,
        limit: int = 4,
        record_type: str | None = None,
        source: str | None = None,
        allowed_record_ids: set[str] | None = None,
    ) -> list[RetrievalHit]:
        """Combine cosine vector rank and lexical rank with reciprocal rank fusion."""
        if allowed_record_ids is not None and not allowed_record_ids:
            return []

        vector_hits = self.search(
            query,
            limit=max(limit * 2, 4),
            record_type=record_type,
            source=source,
            allowed_record_ids=allowed_record_ids,
        )
        where = self._where(record_type, source, allowed_record_ids)
        result = self.collection.get(where=where, include=["documents", "metadatas"])
        ids = result.get("ids", [])
        documents = result.get("documents", [])
        metadatas = result.get("metadatas", [])
        lexical_hits = [
            RetrievalHit(
                id=chunk_id,
                document=document,
                metadata=metadata,
                distance=1.0,
            )
            for chunk_id, document, metadata in zip(
                ids, documents, metadatas, strict=True
            )
        ]
        lexical_hits.sort(
            key=lambda hit: self._lexical_score(query, hit.document),
            reverse=True,
        )

        fused: dict[str, float] = {}
        for rank, hit in enumerate(vector_hits, start=1):
            fused[hit.id] = fused.get(hit.id, 0.0) + 1 / (60 + rank)
        for rank, hit in enumerate(lexical_hits, start=1):
            fused[hit.id] = fused.get(hit.id, 0.0) + 1 / (60 + rank)

        by_id = {hit.id: hit for hit in lexical_hits}
        by_id.update({hit.id: hit for hit in vector_hits})
        ranked_ids = sorted(fused, key=fused.get, reverse=True)
        return [by_id[chunk_id] for chunk_id in ranked_ids[:limit]]

    @staticmethod
    def _lexical_score(query: str, document: str) -> float:
        query_terms = Counter(ChromaCorpusStore._terms(query))
        document_terms = Counter(ChromaCorpusStore._terms(document))
        return sum(
            count * document_terms.get(term, 0)
            for term, count in query_terms.items()
        )

    @staticmethod
    def _terms(text: str) -> list[str]:
        return re.findall(r"[a-z0-9]+", text.lower())

    @staticmethod
    def _where(
        record_type: str | None,
        source: str | None,
        allowed_record_ids: set[str] | None,
    ) -> dict[str, Any] | None:
        filters: list[dict[str, Any]] = []
        if record_type:
            filters.append({"record_type": record_type})
        if source:
            filters.append({"source": source})
        if allowed_record_ids is not None:
            filters.append({"record_id": {"$in": sorted(allowed_record_ids)}})
        if len(filters) == 1:
            return filters[0]
        if len(filters) > 1:
            return {"$and": filters}
        return None


class RAGEngine:
    """Retrieve corpus evidence, augment a prompt, and validate citations."""

    def __init__(
        self,
        store: ChromaCorpusStore,
        provider: LLMProvider | None,
        *,
        chunker: Chunker | None = None,
        config: RAGConfig | None = None,
        model: Runnable[Any, Any] | None = None,
        memory: ConversationMemory | None = None,
    ) -> None:
        self.store = store
        self.provider = provider
        self.chunker = chunker or Chunker()
        self.config = config or RAGConfig()
        self.memory = memory or ConversationMemory()
        self._indexed_fingerprint: str | None = None
        self.model = model or self._provider_model()
        self.retriever = RunnableLambda(
            self._retrieve_context,
            name="atlas-retriever",
        )
        self.answer_prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You are Atlas Copilot. Answer only from the supplied context. "
                    "Cite every factual statement with [n]. If the context is "
                    "insufficient, "
                    f"reply exactly: {NO_ANSWER}",
                ),
                MessagesPlaceholder("history"),
                (
                    "human",
                    "Context:\n{context}\n\nQuestion:\n{question}",
                ),
            ]
        )
        self.rewrite_prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "Rewrite the user's question as a concise retrieval query. "
                    "Preserve named entities and intent. Return only the query.",
                ),
                ("human", "{question}"),
            ]
        )
        self.answer_chain = (
            self.answer_prompt | self.model | StrOutputParser()
            if self.model is not None
            else None
        )
        self.rewrite_chain = (
            self.rewrite_prompt | self.model | StrOutputParser()
            if self.model is not None
            else None
        )

    def index(self, records: list[CorpusRecord]) -> None:
        fingerprint = self._fingerprint(records)
        if fingerprint == self._indexed_fingerprint:
            return
        chunks = self.chunker.chunk_records(records)
        self.store.replace(chunks)
        self._indexed_fingerprint = fingerprint

    async def ask(
        self,
        question: str,
        *,
        record_type: str | None = None,
        source: str | None = None,
        allowed_record_ids: set[str] | None = None,
        conversation_id: str | None = None,
    ) -> AskResponse:
        trace = await self.ask_trace(
            question,
            record_type=record_type,
            source=source,
            allowed_record_ids=allowed_record_ids,
            conversation_id=conversation_id,
        )
        return trace.response

    @traceable(
        name="atlas-rag",
        tags=["atlas-rag", "rag-v2"],
    )
    async def ask_trace(
        self,
        question: str,
        *,
        record_type: str | None = None,
        source: str | None = None,
        allowed_record_ids: set[str] | None = None,
        conversation_id: str | None = None,
    ) -> RAGTrace:
        if get_current_run_tree() is not None:
            set_run_metadata(
                conversation_id=conversation_id or "none",
                thread_id=conversation_id or "none",
            )
        hits, retrieval_query = await self.retrieve(
            question,
            record_type=record_type,
            source=source,
            allowed_record_ids=allowed_record_ids,
            conversation_id=conversation_id,
        )
        if (
            not hits
            or self.model is None
            or self.answer_chain is None
        ):
            return RAGTrace(self._no_answer(), hits, retrieval_query)

        answer = await self.answer_chain.ainvoke(
            {
                "context": self._format_context(hits),
                "question": question,
                "history": self.memory.history(conversation_id),
            },
            config={
                "run_name": "atlas-rag-answer",
                "tags": ["atlas-rag", "rag-v2"],
                "metadata": {
                    "conversation_id": conversation_id or "none",
                    "thread_id": conversation_id or "none",
                },
            },
        )
        response = self._parse_response(answer, hits)
        if not response.found:
            return RAGTrace(self._no_answer(), hits, retrieval_query)

        self.memory.add_turn(conversation_id, question, answer)
        return RAGTrace(
            response,
            hits,
            retrieval_query,
        )

    @traceable(
        name="atlas-rag-stream",
        tags=["atlas-rag", "rag-v2", "stream"],
    )
    async def stream_ask(
        self,
        question: str,
        *,
        record_type: str | None = None,
        source: str | None = None,
        allowed_record_ids: set[str] | None = None,
        conversation_id: str | None = None,
    ) -> AsyncIterator[RAGStreamEvent]:
        if get_current_run_tree() is not None:
            set_run_metadata(
                conversation_id=conversation_id or "none",
                thread_id=conversation_id or "none",
            )
        hits, retrieval_query = await self.retrieve(
            question,
            record_type=record_type,
            source=source,
            allowed_record_ids=allowed_record_ids,
            conversation_id=conversation_id,
        )
        if (
            not hits
            or self.model is None
            or self.answer_chain is None
        ):
            yield RAGStreamEvent("done", self._no_answer())
            return

        answer_parts: list[str] = []
        async for chunk in self.answer_chain.astream(
            {
                "context": self._format_context(hits),
                "question": question,
                "history": self.memory.history(conversation_id),
            },
            config={
                "run_name": "atlas-rag-answer-stream",
                "tags": ["atlas-rag", "rag-v2", "stream"],
                "metadata": {
                    "conversation_id": conversation_id or "none",
                    "thread_id": conversation_id or "none",
                },
            },
        ):
            answer_parts.append(chunk)
            yield RAGStreamEvent("token", chunk)

        answer = "".join(answer_parts).strip()
        response = self._parse_response(answer, hits)
        if response.found:
            self.memory.add_turn(conversation_id, question, answer)
        yield RAGStreamEvent("done", response)

    async def retrieve(
        self,
        question: str,
        *,
        record_type: str | None = None,
        source: str | None = None,
        allowed_record_ids: set[str] | None = None,
        conversation_id: str | None = None,
    ) -> tuple[list[RetrievalHit], str]:
        retrieval = await self.retriever.ainvoke(
            {
                "question": question,
                "record_type": record_type,
                "source": source,
                "allowed_record_ids": allowed_record_ids,
                "conversation_id": conversation_id,
            },
            config={
                "run_name": "atlas-retriever",
                "tags": ["atlas-rag", "retrieval"],
                "metadata": {
                    "conversation_id": conversation_id or "none",
                    "thread_id": conversation_id or "none",
                },
            },
        )
        return retrieval.hits, retrieval.query

    async def _retrieve_context(self, request: dict[str, Any]) -> RetrievalContext:
        question = str(request["question"])
        retrieval_query = question
        if self.config.rewrite and self.model is not None:
            retrieval_query = await self._rewrite_query(question)

        search = self.store.search_hybrid if self.config.hybrid else self.store.search
        search_kwargs: dict[str, Any] = {
            "limit": 4,
            "record_type": request.get("record_type"),
            "source": request.get("source"),
        }
        allowed_record_ids = request.get("allowed_record_ids")
        if allowed_record_ids is not None:
            search_kwargs["allowed_record_ids"] = allowed_record_ids
        hits = await asyncio.to_thread(
            search,
            retrieval_query,
            **search_kwargs,
        )
        if self.config.rerank:
            hits = self._rerank(hits, retrieval_query)
        return RetrievalContext(
            hits=hits,
            query=retrieval_query,
            context=self._format_context(hits),
        )

    async def _rewrite_query(self, question: str) -> str:
        if self.rewrite_chain is None:
            return question
        rewritten = await self.rewrite_chain.ainvoke(
            {"question": question},
            config={
                "run_name": "atlas-query-rewrite",
                "tags": ["atlas-rag", "query-rewrite"],
            },
        )
        rewritten = rewritten.strip().splitlines()[0].strip()
        return rewritten or question

    def _provider_model(self) -> Runnable[Any, Any] | None:
        if self.provider is None:
            return None
        return RunnableLambda(
            self._invoke_provider_model,
            name="atlas-model",
        )

    async def _invoke_provider_model(self, prompt_value: Any) -> AIMessage:
        messages = prompt_value.to_messages()
        system_prompt = str(messages[0].content)
        user_prompt = "\n".join(str(message.content) for message in messages[1:])
        reply = await self.provider.generate(  # type: ignore[union-attr]
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_tokens=700,
        )
        return AIMessage(content=reply.content)

    @staticmethod
    def _format_context(hits: list[RetrievalHit]) -> str:
        return "\n\n".join(
            f"[{number}] {hit.metadata['title']}\n"
            f"Source: {hit.metadata['source']}\n"
            f"{hit.document}"
            for number, hit in enumerate(hits, start=1)
        )

    def _parse_response(
        self,
        answer: str,
        hits: list[RetrievalHit],
    ) -> AskResponse:
        answer = answer.strip()
        citation_numbers = [
            int(value) for value in re.findall(r"\[(\d+)\]", answer)
        ]
        valid_numbers = set(range(1, len(hits) + 1))
        if (
            not citation_numbers
            or any(number not in valid_numbers for number in citation_numbers)
        ):
            return self._no_answer()

        sources = [
            self._source_citation(number, hits[number - 1])
            for number in dict.fromkeys(citation_numbers)
        ]
        return AskResponse(answer=answer, found=True, sources=sources)

    def clear_memory(self, conversation_id: str) -> None:
        self.memory.clear(conversation_id)

    @staticmethod
    def _rerank(
        hits: list[RetrievalHit],
        query: str,
    ) -> list[RetrievalHit]:
        query_terms = set(ChromaCorpusStore._terms(query))

        def score(hit: RetrievalHit) -> float:
            hit_terms = set(ChromaCorpusStore._terms(hit.document))
            overlap = len(query_terms & hit_terms) / max(1, len(query_terms))
            vector_score = max(0.0, 1.0 - hit.distance)
            return overlap + 0.25 * vector_score

        return sorted(hits, key=score, reverse=True)

    def _source_citation(
        self,
        number: int,
        hit: RetrievalHit,
    ) -> SourceCitation:
        metadata = hit.metadata
        return SourceCitation(
            number=number,
            id=str(metadata["record_id"]),
            title=str(metadata["title"]),
            source=str(metadata["source"]),
            record_type=metadata["record_type"],
            chunk_index=int(metadata["chunk_index"]),
            url=metadata.get("url"),
        )

    @staticmethod
    def _no_answer() -> AskResponse:
        return AskResponse(answer=NO_ANSWER, found=False, sources=[])

    @staticmethod
    def _fingerprint(records: list[CorpusRecord]) -> str:
        payload = [
            record.model_dump(mode="json", exclude_none=True) for record in records
        ]
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(encoded.encode()).hexdigest()
