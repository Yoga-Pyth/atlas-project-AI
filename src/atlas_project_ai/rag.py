"""Chunking, local vector storage, retrieval, and cited generation."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from chromadb import PersistentClient
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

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
    ) -> list[RetrievalHit]:
        filters: list[dict[str, str]] = []
        if record_type:
            filters.append({"record_type": record_type})
        if source:
            filters.append({"source": source})
        where: dict[str, Any] | None
        if len(filters) == 1:
            where = filters[0]
        elif len(filters) > 1:
            where = {"$and": filters}
        else:
            where = None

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


class RAGEngine:
    """Retrieve corpus evidence, augment a prompt, and validate citations."""

    def __init__(
        self,
        store: ChromaCorpusStore,
        provider: LLMProvider | None,
        *,
        chunker: Chunker | None = None,
    ) -> None:
        self.store = store
        self.provider = provider
        self.chunker = chunker or Chunker()
        self._indexed_fingerprint: str | None = None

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
    ) -> AskResponse:
        hits = await asyncio.to_thread(
            self.store.search,
            question,
            limit=4,
            record_type=record_type,
            source=source,
        )
        if not hits or self.provider is None:
            return self._no_answer()

        context = "\n\n".join(
            f"[{number}] {hit.metadata['title']}\n"
            f"Source: {hit.metadata['source']}\n"
            f"{hit.document}"
            for number, hit in enumerate(hits, start=1)
        )
        system_prompt = (
            "You are Atlas Copilot. Answer only from the supplied context. "
            "Cite every factual statement with [n]. If the context is insufficient, "
            f"reply exactly: {NO_ANSWER}"
        )
        reply = await self.provider.generate(
            system_prompt=system_prompt,
            user_prompt=f"Context:\n{context}\n\nQuestion:\n{question}",
            max_tokens=700,
        )
        answer = reply.content.strip()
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
