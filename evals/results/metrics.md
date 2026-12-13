# Eval results

Config: generator=extractive (extractive-v1), embeddings=st (sentence-transformers/all-MiniLM-L6-v2), chunking=structure, retrieval=hybrid, K=5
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
| Latency p50 / p95, end to end (ms) | 18.92 / 51.64 | p95 <= 1500 |

| Stage | p50 ms | p95 ms |
|---|---|---|
| embed_query | 8.3 | 9.35 |
| semantic_search | 2.56 | 2.72 |
| keyword_search | 0.27 | 33.44 |
| fusion | 0.04 | 0.05 |
| evidence_gate | 4.18 | 6.71 |
| generation | 4.22 | 6.77 |
| total | 18.92 | 51.64 |
