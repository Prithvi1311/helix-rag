# Helix RAG: permission-aware question answering over company documents

A question-answering system over the documents of a fictional company, Helix Data Corp. It combines keyword and
semantic search, cites the exact document and chunk behind every answer, refuses when the sources don't support an
answer, and enforces role-based access **inside retrieval**, so restricted text never reaches the model. An eval
suite runs in GitHub Actions on every pull request and fails the build on a quality regression or a single
permission leak.

```
data/docs (35 files: PDF, DOCX, MD, TXT)        question + user_role
        |                                               |
   fs_tools.load_document  (headings, tables)           v
        |                                   +-- role filter pushed INTO both searches --+
   structure-aware chunks + heading path    |  Chroma  where={"role_<role>": True}      |
   + access metadata (default: restricted)  |  BM25 index built only from allowed chunks |
        |                                   +-------------------------------------------+
   embeddings -> ChromaDB  +  BM25                     |  reciprocal rank fusion, top K = 5
                                                       v
                                          evidence gate (refuse early if unsupported)
                                                       v
                                  prompt with numbered passages -> LLM (OpenRouter)
                                       or deterministic extractive generator (CI)
                                                       v
                                  citation check -> JSON answer + trace_id -> traces/
```

## Quick start

```bash
pip install -r requirements.txt                 # core (what CI uses)
# optional, for neural embeddings: pip install -r requirements-models.txt

python rag_pipeline.py ingest                   # build ./index from data/docs + data/access_rules.json
python qa_engine.py ask "What is the daily meal limit when travelling?" --role employee
python qa_engine.py ask "What was Q3 revenue?" --role intern            # -> refusal
python qa_engine.py ask "What was Q3 revenue?" --role finance_manager   # -> $48.2M, cited
python qa_engine.py ask "What was Q3 revenue?" --role finance_manager --show-trace
python qa_engine.py trace tr_xxxxxxxxxx         # look up any past trace
python evals/run_evals.py                       # full eval suite + metrics table
python -m pytest -q tests                       # unit tests
```

Example output (the shape required by the assignment):

```json
{
  "question": "What is the daily meal limit when travelling?",
  "user_role": "employee",
  "answer": "Expense: Meals; Limit: $75 per day; Approval needed: None [1].",
  "citations": [{"ref": 1, "doc_id": "hr_travel_policy", "title": "Travel and Expense Policy",
                 "chunk_id": "hr_travel_policy:5", "excerpt": "| Expense | Limit | Approval needed | ..."}],
  "grounded": true,
  "trace_id": "tr_d4b3f62556"
}
```

A refusal is always the same string with no citations, whether the document is forbidden or simply doesn't exist,
so a refusal never reveals that a restricted document exists:
`{"answer": "I don't have enough information to answer that.", "citations": [], "grounded": false, ...}`

### Backends (environment variables)

| Variable | Values | Default |
|---|---|---|
| `EMBED_BACKEND` | `st` (sentence-transformers `all-MiniLM-L6-v2`), `openai` (`text-embedding-3-small`), `lsa` (offline TF-IDF + SVD), `auto` | `auto`: `st` if installed, else `lsa` |
| `LLM_BACKEND` | `openrouter`, `extractive` | `openrouter` if `OPENROUTER_API_KEY` is set, else `extractive` |
| `LLM_MODEL` | any OpenRouter model id | `openai/gpt-4o-mini` |
| `TRACE_DIR` | folder for `traces.jsonl` | `./traces` |

The **extractive generator** is a deterministic stand-in for the LLM: it returns the best-supported sentence or table
row from the retrieved chunks, with its citation. CI uses it so the gate is reproducible and needs no secrets.

### Google Colab

```python
!git clone https://github.com/<your-user>/helix-rag.git
%cd helix-rag
!pip install -q -r requirements-models.txt pandas matplotlib
import os
os.environ["EMBED_BACKEND"] = "st"
os.environ["OPENROUTER_API_KEY"] = "sk-or-..."   # optional
!python rag_pipeline.py ingest
!python qa_engine.py ask "What was Q3 revenue?" --role finance_manager
```
Then open `notebooks/experiments.ipynb` and run all cells.

## Part A: ingestion and retrieval (`rag_pipeline.py`)

* **Loading** uses the Milestone 1 file tools (`fs_tools.py`: `list_files`, `read_file`, `search_in_files`), extended
  with `load_document`, which returns ordered structural blocks instead of flat text:
  Markdown headings and pipe tables; TXT setext headings and tab tables; DOCX heading styles and real Word tables
  (body order preserved); PDF headings recovered from font size and weight with `pdfplumber`, plus its tables.
* **Chunking** is by structure: one chunk per section, the heading path attached
  (`Travel and Expense Policy > Booking > Hotels`), long sections split only at block boundaries, tables never split.
  A fixed-size chunker (`--chunking fixed`) is kept as the baseline for the notebook.
* **Metadata** on every chunk: `doc_id`, `title`, `department`, `sensitivity`, `allowed_roles`, `last_updated`,
  `heading_path`, `source_file`, plus one boolean per role (`role_intern`, `role_exec`, ...) so the vector store can
  filter with a plain equality.
* **Default deny:** a file with no entry in `data/access_rules.json` becomes `sensitivity=restricted`,
  `allowed_roles=[]` (nobody), never public. `it_vendor_contract_notes.md` has no rule on purpose to prove this.
  Unknown roles and unknown sensitivity values are also treated as no access.
* **Vector store:** ChromaDB (persistent, cosine). **Keyword index:** BM25 over the same chunks.
* **Hybrid search:** both lists (top 20 each) are fused with reciprocal rank fusion, `1 / (60 + rank)`, and the
  top K = 5 chunks are returned with their semantic score, BM25 score and both ranks.
* **Optional reranking:** not implemented. The notebook explains where it would help (hybrid loses one question at
  K = 1 to keyword-only).

## Part B: answers, permissions, tracing, evals (`qa_engine.py`, `evals/`)

**Permission-aware retrieval.** The filter is applied in both searches before any text is scored or returned:
Chroma gets `where={"role_<role>": True}`, and the BM25 index for a role is built only from chunks that role may read
(so even IDF statistics don't include restricted text). As defence in depth, the retriever raises `PermissionError`
if a forbidden chunk ever reaches fusion. Filtering the finished answer is not relied on.

**Cited answers.** The prompt numbers each passage and requires a `[n]` citation on every sentence. After
generation, sentences without a valid citation are dropped, citation numbers are re-numbered, and an answer with no
valid citation becomes the refusal. Each citation carries `doc_id`, `chunk_id`, `title` and an excerpt.

**Refusing instead of guessing.** Before calling the model, an evidence gate scores every sentence and table row
of the retrieved chunks against the question (IDF-weighted term coverage with stemming and a small synonym list in
`data/synonyms.json`). It refuses when:
* identifier-like terms in the question (`Q4`, `L7`, `FY2027`) don't appear in the chunk, so "Q4 revenue" is never
  answered with Q3's number;
* a quantity question (how much, limit, port, ...) has no candidate containing a number;
* terms that appear nowhere in the role's readable corpus (`pet`, `SSO`, `cafeteria`) carry double weight;
* the best score is below 0.5.

**Tracing.** Every call appends one JSON line to `traces/traces.jsonl` with: the question and role, the access
filters applied, every retrieved chunk with semantic and keyword scores and ranks, the evidence-gate decision, the
exact prompt, the raw model output, the final answer and citations, latency per stage (embed, semantic search,
keyword search, fusion, gate, generation, total) and a unique `trace_id`, which is returned with the answer.
See `docs/sample_trace.json`.

**Eval suite** (`evals/`):

| File | Purpose |
|---|---|
| `eval_questions.json` | 48 gating questions: 30 answerable (all 8 roles), 12 permission traps, 6 unanswerable |
| `eval_questions_holdout.json` | 15 held-out questions, reported but not gating (see METRICS.md) |
| `metrics.py` | recall@K, MRR, answer correctness, citation accuracy, faithfulness, leak shingles, percentiles |
| `run_evals.py` | runs the suite, the leak sweep, writes `results/`, exits 1 on any failure with `--ci` |
| `thresholds.json` | minimums and maximums; leak rate must be exactly 0 |

### CI (`.github/workflows/evals.yml`)

Runs on every pull request and on pushes to `main`:

1. **`evals` (gating):** install, ingest, unit tests, then `python evals/run_evals.py --ci`. The build fails if any
   metric is below its threshold or if a single leak is detected. Metrics are posted to the job summary and uploaded
   as an artifact.
2. **`evals-llm` (informational):** MiniLM embeddings plus a real LLM when the repository secret
   `OPENROUTER_API_KEY` is set. It doesn't block merges, because LLM output isn't deterministic.

**Seeing CI fail** (demo): `scripts/demo_break.sh` injects a realistic regression.

```bash
git checkout -b demo/break-quality
bash scripts/demo_break.sh gate    # evidence gate too permissive -> refusal accuracy 0.44, build fails
# or
bash scripts/demo_break.sh leak    # undeclared docs default to public -> 555 leaks detected, build fails
git commit -am "demo: regression" && git push -u origin demo/break-quality   # open a PR and watch it go red
```

## Dataset

35 documents across 5 departments (HR 10, Finance 8, Engineering 7, Legal 5, IT 5), in 4 formats
(15 MD, 9 DOCX, 7 PDF, 4 TXT), at 4 sensitivity levels (3 public, 20 internal, 6 confidential, 5 restricted),
plus 1 with no declared rule. Generated reproducibly from `scripts/dataset_source.py` by
`python scripts/build_dataset.py`.

| Role | Can read |
|---|---|
| `intern` | public + internal documents marked for everyone (not benefits, procurement, card, on-call, incident, deployment, contract matrix) |
| `employee` | all public and internal documents |
| `engineer` | + platform architecture |
| `hr_manager` | + salary bands, workforce plan 2027 |
| `finance_manager` | + Q2 / Q3 results, FY2027 budget, pricing guidelines |
| `legal_counsel` | + pending litigation |
| `it_admin` | + architecture, asset inventory, security assessment |
| `exec` | everything except the undeclared document (nobody can read that) |

## Results

See **[METRICS.md](METRICS.md)**. Gating set: recall@5 1.00, MRR 0.98, answer correctness 1.00, citation accuracy
1.00, faithfulness 1.00, **0 leaks in 33,252 checks**, p95 27 ms. Held-out set: answer correctness 0.87
(answerable 9 / 11), refusals 4 / 4.

## Project layout

```
rag_pipeline.py         ingestion, chunking, embeddings, Chroma, BM25, hybrid search
qa_engine.py            cited answers, evidence gate, refusals, tracing, CLI
fs_tools.py             Milestone 1 file tools + structural document loaders
data/docs/              35 documents          data/access_rules.json   per-file access rules
data/synonyms.json      query-expansion list used by the evidence gate
evals/                  questions, metrics, runner, thresholds, results/
tests/                  unit tests (pytest)
notebooks/              experiments.ipynb (chunking, search modes, failure analysis, metrics)
scripts/                dataset builder, notebook builder, demo_break.sh
docs/                   DEMO_SCRIPT.md, sample_trace.json
.github/workflows/      evals.yml
```

## Known limitations

* Numbers in this repo come from offline LSA embeddings and the extractive generator (the build environment had
  no access to HuggingFace or OpenRouter). Re-run the notebook in Colab for MiniLM / LLM numbers.
* The evidence gate is lexical. It was tuned on the gating set; the held-out set shows the realistic level.
* The extractive generator can't reason ("a 4-hour flight is under 6 hours, so economy"); an LLM can.
