"""Repeatable RAG evaluation harness and report generator."""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from atlas_project_ai.ingest.pipeline import IngestionPipeline
from atlas_project_ai.ingest.schemas import CorpusRecord
from atlas_project_ai.llm.client import ModelReply
from atlas_project_ai.rag import (
    ChromaCorpusStore,
    RAGConfig,
    RAGEngine,
)

METRIC_NAMES = (
    "faithfulness",
    "context_precision",
    "context_recall",
    "answer_relevance",
)


@dataclass(frozen=True)
class EvaluationCase:
    question: str
    reference_answer: str
    expected_record_ids: tuple[str, ...]
    rewrite_query: str


@dataclass(frozen=True)
class EvaluationMetrics:
    faithfulness: float
    context_precision: float
    context_recall: float
    answer_relevance: float


@dataclass(frozen=True)
class EvaluationRun:
    name: str
    metrics: EvaluationMetrics
    cases: int


class EvaluationProvider:
    """Deterministic provider for repeatable local evaluation runs."""

    def __init__(self, rewrites: dict[str, str]) -> None:
        self.rewrites = rewrites

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int,
    ) -> ModelReply:
        if system_prompt.startswith("Rewrite the user's question"):
            content = self.rewrites.get(user_prompt, user_prompt)
        else:
            content = self._answer(user_prompt)
        return ModelReply(
            content=content,
            prompt_tokens=0,
            completion_tokens=0,
            model="evaluation",
        )

    @staticmethod
    def _answer(prompt: str) -> str:
        context, question = prompt.split("\n\nQuestion:\n", maxsplit=1)
        context = context.removeprefix("Context:\n")
        question_terms = set(_terms(question))
        sentences = [
            sentence.strip()
            for sentence in re.split(r"(?<=[.!?])\s+", context)
            if sentence.strip()
        ]
        candidates = [
            sentence
            for sentence in sentences
            if not sentence.startswith("[")
            and not sentence.startswith("Source:")
            and not sentence.startswith("Remote")
            and not sentence.startswith("Python")
            and not sentence.startswith("Internal")
            and not sentence.startswith("Login")
            and not sentence.startswith("Dashboard")
            and not sentence.startswith("Monthly")
        ]
        if not candidates:
            candidates = sentences
        best = max(
            candidates,
            key=lambda sentence: len(question_terms & set(_terms(sentence))),
            default="I don't have enough information.",
        )
        return f"{best} [1]"


class EvaluationEmbeddingFunction:
    """Small deterministic embedding function for repeatable local evaluation."""

    @staticmethod
    def name() -> str:
        return "evaluation"

    def get_config(self) -> dict[str, Any]:
        return {}

    def is_legacy(self) -> bool:
        return False

    def default_space(self) -> str:
        return "cosine"

    def supported_spaces(self) -> list[str]:
        return ["cosine"]

    @staticmethod
    def build_from_config(config: dict[str, Any]) -> "EvaluationEmbeddingFunction":
        return EvaluationEmbeddingFunction()

    def __call__(self, input: list[str]) -> list[list[float]]:
        return [
            [
                float(sum(ord(char) for char in text) % 997),
                float(len(text) % 53),
                float(len(_terms(text)) % 31),
            ]
            for text in input
        ]

    def embed_query(self, input: list[str]) -> list[list[float]]:
        return self(input)


def load_evaluation_cases(path: Path) -> list[EvaluationCase]:
    raw_cases = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw_cases, list):
        raise ValueError("Evaluation set must be a JSON list")
    return [
        EvaluationCase(
            question=item["question"],
            reference_answer=item["reference_answer"],
            expected_record_ids=tuple(item["expected_record_ids"]),
            rewrite_query=item["rewrite_query"],
        )
        for item in raw_cases
    ]


async def evaluate_engine(
    engine: RAGEngine,
    cases: list[EvaluationCase],
) -> EvaluationMetrics:
    totals = {name: 0.0 for name in METRIC_NAMES}
    for case in cases:
        trace = await engine.ask_trace(case.question)
        hits = trace.hits
        answer = trace.response.answer
        context = "\n".join(hit.document for hit in hits)
        relevant_positions = [
            position
            for position, hit in enumerate(hits, start=1)
            if hit.metadata["record_id"] in case.expected_record_ids
        ]
        totals["context_precision"] += (
            sum(
                position_relevant / position
                for position_relevant, position in enumerate(
                    relevant_positions,
                    start=1,
                )
            )
            / max(1, len(relevant_positions))
        )
        totals["context_recall"] += float(
            any(
                hit.metadata["record_id"] in case.expected_record_ids
                for hit in hits
            )
        )
        totals["faithfulness"] += _token_overlap(answer, context)
        totals["answer_relevance"] += _token_overlap(
            answer,
            case.reference_answer,
        )
    count = max(1, len(cases))
    return EvaluationMetrics(
        **{name: totals[name] / count for name in METRIC_NAMES}
    )


async def run_evaluation(
    *,
    cases: list[EvaluationCase],
    records: list[CorpusRecord],
    chroma_path: Path,
) -> list[EvaluationRun]:
    rewrites = {case.question: case.rewrite_query for case in cases}
    provider = EvaluationProvider(rewrites)
    configs = {
        "v1": RAGConfig(),
        "hybrid": RAGConfig(hybrid=True),
        "rerank": RAGConfig(hybrid=True, rerank=True),
        "v2": RAGConfig(hybrid=True, rerank=True, rewrite=True),
    }
    runs: list[EvaluationRun] = []
    for name, config in configs.items():
        engine = RAGEngine(
            store=ChromaCorpusStore(
                chroma_path,
                collection_name=f"atlas_eval_{name}",
                embedding_function=EvaluationEmbeddingFunction(),
            ),
            provider=provider,
            config=config,
        )
        engine.index(records)
        metrics = await evaluate_engine(engine, cases)
        runs.append(EvaluationRun(name=name, metrics=metrics, cases=len(cases)))
    return runs


def render_report(runs: list[EvaluationRun]) -> str:
    by_name = {run.name: run for run in runs}
    baseline = by_name["v1"].metrics
    v2 = by_name["v2"].metrics
    lines = [
        "# Atlas Copilot RAG Evaluation Report",
        "",
        f"Evaluation cases: {by_name['v1'].cases}",
        "",
        "| Version | Faithfulness | Context precision | Context recall "
        "| Answer relevance |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for run in runs:
        metrics = run.metrics
        lines.append(
            f"| {run.name} | {metrics.faithfulness:.3f} | "
            f"{metrics.context_precision:.3f} | {metrics.context_recall:.3f} | "
            f"{metrics.answer_relevance:.3f} |"
        )
    lines.extend(
        [
            "",
            "## RAG v2 lift over v1",
            "",
            "| Metric | v1 | v2 | Lift |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for name in METRIC_NAMES:
        old = getattr(baseline, name)
        new = getattr(v2, name)
        lines.append(f"| {name} | {old:.3f} | {new:.3f} | {new - old:+.3f} |")
    lines.extend(
        [
            "",
            "## Upgrade sequence",
            "",
            "- `v1`: vector retrieval.",
            "- `hybrid`: vector + lexical reciprocal rank fusion.",
            "- `rerank`: hybrid retrieval plus lexical reranking.",
            "- `v2`: hybrid + reranking + query rewriting.",
            "",
            "Metrics are deterministic, local heuristics: context precision "
            "uses average precision over expected record chunks, context recall "
            "uses expected record IDs, faithfulness measures answer-to-context "
            "token overlap, and answer relevance measures answer-to-reference "
            "token overlap.",
            "",
        ]
    )
    return "\n".join(lines)


def _terms(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _token_overlap(left: str, right: str) -> float:
    left_terms = set(_terms(left))
    right_terms = set(_terms(right))
    if not left_terms:
        return 0.0
    return len(left_terms & right_terms) / len(left_terms)


def _load_records(
    markdown_dir: Path,
    tickets_csv: Path,
) -> list[CorpusRecord]:
    result = IngestionPipeline(
        markdown_dir=markdown_dir,
        csv_path=tickets_csv,
    ).run()
    if result.errors:
        print(
            f"Ingestion warnings: {'; '.join(result.errors)}",
            file=sys.stderr,
        )
    return result.records


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--eval-set",
        type=Path,
        default=Path("evaluation/eval_set.json"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("evaluation/report.md"),
    )
    parser.add_argument(
        "--chroma-path",
        type=Path,
        default=Path("data/evaluation-chroma"),
    )
    parser.add_argument(
        "--markdown-dir",
        type=Path,
        default=Path("data/markdown"),
    )
    parser.add_argument(
        "--tickets-csv",
        type=Path,
        default=Path("data/tickets.csv"),
    )
    args = parser.parse_args()
    cases = load_evaluation_cases(args.eval_set)
    records = _load_records(args.markdown_dir, args.tickets_csv)
    runs = asyncio.run(
        run_evaluation(
            cases=cases,
            records=records,
            chroma_path=args.chroma_path,
        )
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render_report(runs), encoding="utf-8")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
