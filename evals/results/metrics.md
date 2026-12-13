# Eval results

Config: generator=extractive (extractive-v1), embeddings=lsa (lsa-tfidf-svd-64), chunking=structure, retrieval=hybrid, K=5
Questions: 48 (30 answerable, 12 permission traps, 6 unanswerable)

| Metric | Value | Threshold |
|---|---|---|
| Recall@5 | 1.000 | >= 0.9 |
| MRR | 0.983 | >= 0.8 |
| Answer correctness (all questions) | 1.000 | >= 0.85 |
| - answerable questions | 1.000 | |
| - refusals (traps + unanswerable) | 1.000 | >= 0.95 |
| Citation accuracy | 1.000 | >= 0.85 |
| Faithfulness | 1.000 | >= 0.9 |
| Permission leak rate | 0.0000 (0 / 33252 checks) | <= 0.0 |
| Latency p50 / p95, end to end (ms) | 7.7 / 27.02 | p95 <= 1500 |

| Stage | p50 ms | p95 ms |
|---|---|---|
| embed_query | 1.42 | 2.18 |
| semantic_search | 1.95 | 2.37 |
| keyword_search | 0.21 | 19.54 |
| fusion | 0.03 | 0.05 |
| evidence_gate | 2.29 | 4.62 |
| generation | 2.21 | 4.52 |
| total | 7.7 | 27.02 |
