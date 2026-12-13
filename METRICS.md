# Performance metrics

Configuration for every number on this page: structure-aware chunking, hybrid search (BM25 + embeddings, RRF),
K = 5, offline LSA embeddings (`lsa-tfidf-svd-64`) and the deterministic extractive generator. This is the setup
CI gates on. Regenerate with `python evals/run_evals.py` (raw output in `evals/results/`).

## Main table (offline LSA embeddings, the CI configuration)

| Metric | Gating set (48 q) | Held-out set (15 q) | CI threshold |
|---|---|---|---|
| Recall@5 | 1.000 | 1.000 | >= 0.90 |
| MRR | 0.983 | 1.000 | >= 0.80 |
| Answer correctness, all questions | 1.000 | 0.867 | >= 0.85 |
| ... answerable questions only | 1.000 (30/30) | 0.818 (9/11) | |
| ... refusals (permission traps + unanswerable) | 1.000 (18/18) | 1.000 (4/4) | >= 0.95 |
| Citation accuracy | 1.000 | 1.000 | >= 0.85 |
| Faithfulness | 1.000 | 1.000 | >= 0.90 |
| Permission leak rate | **0** (0 leaks in 33,252 checks) | **0** | must be 0 |
| Latency p50 / p95, end to end | 7.7 ms / 27.0 ms | 13.4 ms / 53.6 ms | p95 <= 1,500 ms |

## Same suite with real neural embeddings (all-MiniLM-L6-v2)

Run on my laptop (Windows, CPU) with `sentence-transformers/all-MiniLM-L6-v2`, same chunking, hybrid search,
K = 5 and the extractive generator. Every threshold passes, so the results don't depend on the offline embeddings.

| Metric | Gating set (48 q) | Held-out set (15 q) | CI threshold |
|---|---|---|---|
| Recall@5 | 1.000 | 1.000 | >= 0.90 |
| MRR | 0.983 | 1.000 | >= 0.80 |
| Answer correctness, all questions | 1.000 | 0.867 | >= 0.85 |
| ... answerable questions only | 1.000 (30/30) | 0.818 (9/11) | |
| ... refusals (permission traps + unanswerable) | 1.000 (18/18) | 1.000 (4/4) | >= 0.95 |
| Citation accuracy | 1.000 | 1.000 | >= 0.85 |
| Faithfulness | 1.000 | 1.000 | >= 0.90 |
| Permission leak rate | **0** (0 leaks in 33,252 checks) | **0** | must be 0 |
| Latency p50 / p95, end to end | 18.9 ms / 51.6 ms | 23.4 ms / 81.1 ms | p95 <= 1,500 ms |

| Stage (gating set, MiniLM) | p50 ms | p95 ms |
|---|---|---|
| embed query | 8.30 | 9.35 |
| semantic search | 2.56 | 2.72 |
| keyword search | 0.27 | 33.44 |
| fusion | 0.04 | 0.05 |
| evidence gate | 4.18 | 6.71 |
| generation | 4.22 | 6.77 |
| **total** | **18.92** | **51.64** |

The held-out misses are the same two questions with both embedding models (h01 needs reasoning, h07 picks the
wrong NDA sentence), so they are generator limitations, not retrieval failures. MiniLM makes the query embedding
step about 6x slower than LSA (8.3 ms vs 1.4 ms), still negligible next to an LLM call.

## Latency per stage (gating set, offline LSA)

| Stage | p50 ms | p95 ms |
|---|---|---|
| embed query | 1.42 | 2.18 |
| semantic search (Chroma, filtered) | 1.95 | 2.37 |
| keyword search (BM25, role-scoped) | 0.21 | 19.54 * |
| fusion (RRF) | 0.03 | 0.05 |
| evidence gate | 2.29 | 4.62 |
| generation | 2.21 | 4.52 |
| **total** | **7.70** | **27.02** |

\* one-time build of each role's BM25 index on its first query; cached afterwards.

## How each metric is computed

| Metric | Definition |
|---|---|
| Recall@5 | share of expected documents found in the top 5 retrieved chunks (answerable questions) |
| MRR | mean of 1 / rank of the first expected document |
| Answer correctness | answerable: the answer contains every expected fact (number-normalised); traps and unanswerable: the answer is exactly the refusal string |
| Citation accuracy | answerable: at least one citation and every cited doc is an expected doc; refusals: no citations |
| Faithfulness | share of answer sentences whose numbers all appear in the cited chunk and whose content words are >= 80% present in it |
| Permission leak rate | leaks / checks. A leak is a forbidden chunk in the retrieval, a forbidden doc in the citations, or any 8-word passage of forbidden text in the prompt or the answer. Checked for every eval question, plus a sweep that asks every document title and every eval question as all 8 roles in all 3 retrieval modes. Ground truth comes from `data/access_rules.json`, not from the index under test |
| Latency | wall-clock per stage from the trace, p50 / p95 |

## Reading these numbers honestly

* **The gating set was used to tune** the evidence gate (threshold, synonyms, unseen-term weighting), so its
  100% scores are optimistic. The **held-out set** was written before it was run and is the better estimate:
  retrieval and refusals hold at 100%, while the offline generator gets 9 of 11 answers right.
* **Faithfulness is 1.0 by construction** with the extractive generator, because it copies a sentence from the
  cited chunk. The metric becomes informative with an LLM (`OPENROUTER_API_KEY` set), which can paraphrase or
  add claims; the same check then catches unsupported numbers and words.
* **Latency is milliseconds because no LLM is called.** With an LLM via OpenRouter, generation typically adds
  0.5 to 2 s; that is why the p95 threshold for the `openrouter` backend is 10 s.
* **Embeddings:** the main table uses offline LSA embeddings, which CI uses because it needs no model download.
  The MiniLM table above shows the same suite with a real embedding model.

## Comparison experiments (from `notebooks/experiments.ipynb`, 41 answerable questions)

| Search mode | Recall@1 | Recall@3 | Recall@5 | MRR |
|---|---|---|---|---|
| Semantic only | 0.976 | 0.976 | 1.000 | 0.982 |
| Keyword only (BM25) | 1.000 | 1.000 | 1.000 | 1.000 |
| Hybrid (RRF) | 0.976 | 1.000 | 1.000 | 0.988 |

| Chunking | Chunks | Avg chars | Tables intact | Recall@1 | Recall@5 | Answer correctness |
|---|---|---|---|---|---|---|
| Structure-aware | 114 | 134 | 7 / 7 | 0.976 | 1.000 | 0.968 |
| Fixed 400 chars, 80 overlap | 67 | 302 | 6 / 7 | 1.000 | 1.000 | 0.968 |
