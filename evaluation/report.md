# Atlas Copilot RAG Evaluation Report

Evaluation cases: 6

| Version | Faithfulness | Context precision | Context recall | Answer relevance |
| --- | ---: | ---: | ---: | ---: |
| v1 | 0.858 | 0.528 | 0.667 | 0.226 |
| hybrid | 0.885 | 0.764 | 1.000 | 0.280 |
| rerank | 0.885 | 0.917 | 1.000 | 0.280 |
| v2 | 0.880 | 1.000 | 1.000 | 0.421 |

## RAG v2 lift over v1

| Metric | v1 | v2 | Lift |
| --- | ---: | ---: | ---: |
| faithfulness | 0.858 | 0.880 | +0.022 |
| context_precision | 0.528 | 1.000 | +0.472 |
| context_recall | 0.667 | 1.000 | +0.333 |
| answer_relevance | 0.226 | 0.421 | +0.195 |

## Upgrade sequence

- `v1`: vector retrieval.
- `hybrid`: vector + lexical reciprocal rank fusion.
- `rerank`: hybrid retrieval plus lexical reranking.
- `v2`: hybrid + reranking + query rewriting.

Metrics are deterministic, local heuristics: context precision uses average precision over expected record chunks, context recall uses expected record IDs, faithfulness measures answer-to-context token overlap, and answer relevance measures answer-to-reference token overlap.
