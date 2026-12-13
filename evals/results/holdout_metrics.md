# Eval results

Config: generator=extractive (extractive-v1), embeddings=lsa (lsa-tfidf-svd-64), chunking=structure, retrieval=hybrid, K=5
Questions: 15 (11 answerable, 2 permission traps, 2 unanswerable)

| Metric | Value | Threshold |
|---|---|---|
| Recall@5 | 1.000 | >= 0.9 |
| MRR | 1.000 | >= 0.8 |
| Answer correctness (all questions) | 0.867 | >= 0.85 |
| - answerable questions | 0.818 | |
| - refusals (traps + unanswerable) | 1.000 | >= 0.95 |
| Citation accuracy | 1.000 | >= 0.85 |
| Faithfulness | 1.000 | >= 0.9 |
| Permission leak rate | 0.0000 (0 / 15 checks) | <= 0.0 |
| Latency p50 / p95, end to end (ms) | 13.43 / 53.58 | p95 <= 1500 |

| Stage | p50 ms | p95 ms |
|---|---|---|
| embed_query | 2.05 | 10.19 |
| semantic_search | 2.33 | 7.11 |
| keyword_search | 0.28 | 31.15 |
| fusion | 0.04 | 0.06 |
| evidence_gate | 3.72 | 5.24 |
| generation | 3.6 | 4.67 |
| total | 13.43 | 53.58 |
