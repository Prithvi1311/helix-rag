# Eval results

Config: generator=extractive (extractive-v1), embeddings=st (sentence-transformers/all-MiniLM-L6-v2), chunking=structure, retrieval=hybrid, K=5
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
| Latency p50 / p95, end to end (ms) | 23.43 / 81.1 | p95 <= 1500 |

| Stage | p50 ms | p95 ms |
|---|---|---|
| embed_query | 8.44 | 12.36 |
| semantic_search | 2.57 | 19.53 |
| keyword_search | 0.29 | 36.68 |
| fusion | 0.04 | 0.05 |
| evidence_gate | 4.56 | 6.86 |
| generation | 4.81 | 6.7 |
| total | 23.43 | 81.1 |
