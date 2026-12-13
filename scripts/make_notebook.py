"""Generate notebooks/experiments.ipynb (then execute it with nbconvert)."""
from pathlib import Path

import nbformat as nbf

ROOT = Path(__file__).resolve().parents[1]
cells = []
md = lambda s: cells.append(nbf.v4.new_markdown_cell(s.strip()))  # noqa: E731
code = lambda s: cells.append(nbf.v4.new_code_cell(s.strip()))   # noqa: E731

md("""
# Enterprise RAG over company documents: experiments and analysis

This notebook covers the three required experiments and the final metrics:

1. Structure-aware chunking vs fixed-size chunking
2. Semantic-only vs keyword-only vs hybrid search (recall@K, MRR)
3. A failure found in my own evals, and how I fixed it
4. Final metrics table and two demo questions with a trace

**Run it in Colab.** Uncomment the first cell. With `EMBED_BACKEND=st` it uses `all-MiniLM-L6-v2`
embeddings, and with `OPENROUTER_API_KEY` set it uses a real LLM. With neither, it falls back to the offline,
deterministic setup that CI uses (LSA embeddings + the extractive generator). The saved outputs below come from that
offline setup.
""")

code("""
# --- Colab setup (uncomment) ---
# !git clone https://github.com/<your-user>/helix-rag.git
# %cd helix-rag
# !pip install -q -r requirements-models.txt pandas matplotlib
# import os
# os.environ["EMBED_BACKEND"] = "st"                  # all-MiniLM-L6-v2
# os.environ["OPENROUTER_API_KEY"] = "sk-or-..."      # optional: real LLM answers
# os.environ["LLM_MODEL"] = "openai/gpt-4o-mini"
""")

code("""
import os, sys, json, logging
from pathlib import Path
if Path.cwd().name == "notebooks":
    os.chdir("..")
sys.path.insert(0, str(Path.cwd()))
os.environ.setdefault("TRACE_DIR", "traces")
logging.disable(logging.WARNING)

import pandas as pd
import matplotlib.pyplot as plt
import rag_pipeline as rp
from qa_engine import QAEngine
from evals.run_evals import run_suite, load_questions, metrics_table
from evals import metrics as M

EMBED = os.getenv("EMBED_BACKEND", "auto")
MAIN_Q = load_questions("evals/eval_questions.json")
HOLD_Q = load_questions("evals/eval_questions_holdout.json")
ALL_Q = MAIN_Q + HOLD_Q
ANSWERABLE = [q for q in ALL_Q if q["type"] == "answerable"]

# chart style: recessive grid, fixed categorical order
COLORS = ["#257de0", "#f47230", "#00b894"]
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.color": "#e6e6e6", "axes.axisbelow": True, "font.size": 10,
                     "axes.edgecolor": "#999999", "text.color": "#191919"})
print("embedding backend requested:", EMBED, "| LLM:", "openrouter" if os.getenv("OPENROUTER_API_KEY") else "extractive")
""")

md("## The dataset")
code("""
rules = json.load(open("data/access_rules.json"))
files = sorted(os.listdir("data/docs"))
rows = []
for f in files:
    r = rules.get(f)
    rows.append({"file": f, "format": f.rsplit(".", 1)[1],
                 "department": r["department"] if r else "(none)",
                 "sensitivity": r["sensitivity"] if r else "UNDECLARED -> restricted",
                 "allowed_roles": ", ".join(r["allowed_roles"]) if r else "(nobody)"})
docs = pd.DataFrame(rows)
print(len(docs), "documents")
display(pd.crosstab(docs.department, docs.sensitivity, margins=True))
display(docs.format.value_counts().to_frame("files"))
display(pd.Series([q["type"] for q in MAIN_Q]).value_counts().to_frame("gating eval questions"))
""")

md("""
## Experiment 1: structure-aware vs fixed-size chunking

Both indexes use the same embeddings, the same BM25 and the same hybrid fusion. Only the chunker differs:

* **structure**: one chunk per section, heading path attached (`Travel and Expense Policy > Meals`), tables never split
* **fixed**: 400-character windows with 80 characters of overlap over the flattened text

Besides retrieval and answer quality I measure **table integrity**: the share of source tables that end up whole
inside a single chunk.
""")
code("""
idx = {"structure": Path("index"), "fixed": Path("index_fixed")}
manifests = {name: rp.ingest(index_dir=p, chunking=name, embed_backend=EMBED) for name, p in idx.items()}

def table_integrity(index_dir):
    import fs_tools
    chunks = [json.loads(l)["body"] for l in open(Path(index_dir) / "chunks.jsonl")]
    tables = [b["text"] for f in fs_tools.list_files("data/docs") for b in fs_tools.load_document(f) if b["type"] == "table"]
    return sum(any(t in c for c in chunks) for t in tables) / len(tables), len(tables)

def retrieval_metrics(engine, questions, mode="hybrid", ks=(1, 3, 5)):
    out = {f"recall@{k}": 0.0 for k in ks}; out["MRR"] = 0.0
    for q in questions:
        docs_ = [r.doc_id for r in engine.retriever.search(q["question"], q["user_role"], k=max(ks), mode=mode)]
        for k in ks:
            out[f"recall@{k}"] += M.recall_at_k(docs_, q["expected_doc_ids"], k)
        out["MRR"] += M.reciprocal_rank(docs_, q["expected_doc_ids"])
    return {k: round(v / len(questions), 3) for k, v in out.items()}

rows = []
for name, p in idx.items():
    eng = QAEngine(p, write_traces=False)
    suite = run_suite(eng, ALL_Q, sweep=False)["metrics"]
    integ, n_tables = table_integrity(p)
    chunk_lens = [len(json.loads(l)["body"]) for l in open(p / "chunks.jsonl")]
    rows.append({"chunking": name, "chunks": manifests[name]["chunks"], "avg chars": round(sum(chunk_lens) / len(chunk_lens)),
                 "tables intact": f"{integ:.0%} of {n_tables}",
                 **retrieval_metrics(eng, ANSWERABLE),
                 "answer correctness": round(suite["answer_correctness"], 3),
                 "citation accuracy": round(suite["citation_accuracy"], 3)})
chunk_df = pd.DataFrame(rows).set_index("chunking")
chunk_df
""")
code("""
# Where does fixed-size chunking hurt? A table split across two windows:
fixed_chunks = [json.loads(l) for l in open("index_fixed/chunks.jsonl") if json.loads(l)["doc_id"] == "hr_travel_policy"]
for c in fixed_chunks:
    if "| Meals" in c["body"] or "Ground transport" in c["body"]:
        print("---", c["chunk_id"], "| heading path:", c["heading_path"]); print(c["body"][:400])
""")
md("""
**Reading the result (honest version).** On this corpus the two chunkers tie on retrieval and answer metrics:
the documents are short (one to two thousand characters), so a 400-character window usually holds a whole
section anyway, and BM25 still finds the right file. Structure-aware chunking wins on things the metrics above
don't capture:

* **Tables stay whole:** 7 of 7 vs 6 of 7. The fixed chunker cut the travel allowance table in two (see the
  output above), so a question about a lower row would only see half the table.
* **Clean citation units:** fixed chunks start mid-word ("w York, London...") and every one carries only the
  document title as its heading path, so a citation can't say *which section* backs a claim.
* **Smaller, focused chunks** (134 vs 302 characters on average), which keeps the prompt short.

With long documents (a 40-page policy manual), fixed windows would also hurt recall, because a section's heading
and its content end up in different windows. This dataset is too small to show that, and I am not claiming it does.
""")

md("""
## Experiment 2: semantic-only vs keyword-only vs hybrid search

Same structure-aware index, three retrieval modes, recall@K for K = 1, 3, 5 over all answerable questions
(gating set + held-out set). Hybrid uses reciprocal rank fusion: `score = sum 1 / (60 + rank)` over the
semantic and BM25 lists.
""")
code("""
eng = QAEngine("index", write_traces=False)
mode_rows = {mode: retrieval_metrics(eng, ANSWERABLE, mode=mode) for mode in ("semantic", "keyword", "hybrid")}
mode_df = pd.DataFrame(mode_rows).T
print("embedding model:", eng.retriever.manifest["embed_model"], "|", len(ANSWERABLE), "answerable questions")
mode_df
""")
code("""
fig, ax = plt.subplots(figsize=(7, 3.4))
ks = ["recall@1", "recall@3", "recall@5", "MRR"]
w = 0.26
for i, (mode, color) in enumerate(zip(["semantic", "keyword", "hybrid"], COLORS)):
    xs = [j + (i - 1) * w for j in range(len(ks))]
    ax.bar(xs, [mode_df.loc[mode, k] for k in ks], width=w - 0.03, color=color, label=mode)
ax.set_xticks(range(len(ks)), ks)
ax.set_ylim(0, 1.05); ax.set_ylabel("score")
ax.set_title("Retrieval quality by search mode", loc="left")
ax.legend(frameon=False, ncol=3, loc="lower right", bbox_to_anchor=(1, 1.0))
plt.tight_layout(); plt.show()
""")
code("""
# Which questions does each single mode miss at K=1?
miss = []
for q in ANSWERABLE:
    row = {"id": q["id"], "question": q["question"]}
    for mode in ("semantic", "keyword", "hybrid"):
        top = eng.retriever.search(q["question"], q["user_role"], k=1, mode=mode)
        row[mode] = "ok" if top and top[0].doc_id in q["expected_doc_ids"] else "miss"
    miss.append(row)
miss_df = pd.DataFrame(miss)
miss_df[(miss_df[["semantic", "keyword", "hybrid"]] == "miss").any(axis=1)]
""")
md("""
**Reading the result (honest version).** With the offline LSA embeddings, **keyword search alone is the best
single list** on this corpus: policy questions reuse the documents' own words (stipend, SEV1, 401(k)), and BM25
gets every answerable question right at K=1. Hybrid ties keyword at K=3 and K=5, but at K=1 it loses one question
(q21, "How much will we pay to acquire DataLoom?"): the semantic list ranks a different chunk first, and RRF gives
both lists equal weight. That is the known trade-off of rank fusion with one weak list.

Why keep hybrid anyway: K=5 is what the answer step consumes, and there hybrid is at 1.0; and the semantic list
is the one that catches paraphrases with no shared words, which LSA is too weak to show here. **Run this cell in
Colab with `EMBED_BACKEND=st` (MiniLM)** to see the semantic row with a real embedding model. A weighted RRF or a
reranker on the fused top 20 would be the next step if hybrid still trails keyword at K=1.
""")

md("""
## Experiment 3: a failure I found in my own evals, and the fix

**What happened.** After tuning the evidence gate on the 48 gating questions everything passed at 100%, which
was suspicious. So I wrote 15 **new held-out questions** before running them, and ran them once. Answer
correctness on held-out answerable questions was only **6 / 11**. The saved run is
`evals/results/holdout_v1_before_fix.json`:
""")
code("""
before = json.load(open("evals/results/holdout_v1_before_fix.json"))
after_eng = QAEngine("index", write_traces=False)
after = run_suite(after_eng, HOLD_Q, sweep=False)
cmp = pd.DataFrame([{"id": b["id"], "question": b["question"], "before (v1)": b["answer"][:70], "after fix": a["answer"][:70],
                     "v1 ok": b["correct"], "now ok": a["correct"]}
                    for b, a in zip(before["rows"], after["rows"])])
pd.set_option("display.max_colwidth", 80)
cmp[cmp["v1 ok"] != cmp["now ok"]]
""")
md("""
**Root causes** (read from the traces of the failing questions):

1. *Plain numbers were treated as identifiers.* The gate requires identifiers such as `Q3`, `L3` or `2027` to
   appear in the evidence, so that "Q4 revenue" is never answered with Q3's figure. But the rule fired on
   *any* token with a digit, so "a **4** hour flight" required the literal "4" in the policy and was refused.
2. *Identifiers were checked per sentence instead of per chunk.* "How much cash did we have at the end of **Q2**?"
   was refused because the answer sentence ("ended the quarter with $92 million") doesn't repeat "Q2"; only the
   document title does. Same for SEV2 in the postmortem rule.
3. *Each sentence was scored in isolation.* "Closing is expected in February 2027" lost to unrelated sentences
   because "DataLoom" sits in the sentence before it.

**Fix** (general, not question-specific):
* an identifier is a token that mixes letters and digits (`q3`, `fy2027`, `sev2`) or is a year; plain values are not
* identifiers and topic are checked against the **whole chunk** (title + heading path + body)
* answer score = 0.6 x sentence coverage + 0.4 x chunk coverage

Held-out answerable correctness went from 6/11 to 9/11 with no change on refusals (h03, h08, h10 fixed). Two
misses remain: h01 is no longer refused but returns the business-class rule instead of saying "economy"
(that needs reasoning: 4 hours < 6 hours), and h07 picks the wrong NDA sentence. An LLM generator handles both; the
extractive generator is a deterministic stand-in for CI. **Caveat:** after using the held-out set once for
diagnosis it is no longer fully unbiased, so I report it separately and do not gate CI on it.
""")
md("### Ablation: what each refusal safeguard buys")
code("""
ablations = [("full system", {}),
             ("no identifier rule", dict(strict_identifiers=False)),
             ("no unseen-term weighting", dict(oov_weight=1.0)),
             ("neither safeguard", dict(strict_identifiers=False, oov_weight=1.0)),
             ("sentence-only scoring (v1)", dict(unit_weight=1.0)),
             ("looser gate (0.3)", dict(gate_min_coverage=0.3))]
abl = []
for name, kw in ablations:
    m = run_suite(QAEngine("index", write_traces=False, **kw), ALL_Q, sweep=False)["metrics"]
    abl.append({"variant": name, "answerable correctness": round(m["answerable_correctness"], 3),
                "refusal accuracy": round(m["refusal_accuracy"], 3)})
pd.DataFrame(abl).set_index("variant")
""")
md("""
The identifier rule and the unseen-term weighting cover for each other: removing either one alone costs little,
but removing both lets "What was Q4 2026 revenue?"-style questions through with a wrong figure.
""")

md("## Final metrics (gating eval set, with the full leak sweep)")
code("""
import json as _json
final = run_suite(QAEngine("index", write_traces=True), MAIN_Q, sweep=True)
thresholds = _json.load(open("evals/thresholds.json"))
print(metrics_table(final, thresholds))
""")
code("""
lat = final["metrics"]["latency_ms"]
stages = [s for s in lat if s != "total_ms"]
fig, ax = plt.subplots(figsize=(7, 2.8))
y = range(len(stages))
ax.barh([i + 0.18 for i in y], [lat[s]["p50"] for s in stages], height=0.34, color=COLORS[0], label="p50")
ax.barh([i - 0.18 for i in y], [lat[s]["p95"] for s in stages], height=0.34, color=COLORS[1], label="p95")
ax.set_yticks(list(y), [s.replace("_ms", "") for s in stages]); ax.invert_yaxis()
ax.set_xlabel("milliseconds"); ax.set_title("Latency per stage", loc="left")
ax.legend(frameon=False, loc="lower right"); plt.tight_layout(); plt.show()
""")

md("""
The p95 spike in keyword search is a one-time cost: the role-scoped BM25 index is built on the first query for
each role and cached after that (p50 is 0.2 ms). In a long-running service it would be built at start-up.
Note these latencies use the offline generator; with an LLM, generation dominates (typically 0.5 to 2 s).
""")
md("## Demo: same question, two roles, and the trace behind an answer")
code("""
eng = QAEngine("index")
for role in ("intern", "finance_manager"):
    print(json.dumps(eng.answer("What was Q3 revenue?", role), indent=2))
""")
code("""
r = eng.answer("What is the daily meal limit when travelling?", "employee")
print(json.dumps(r, indent=2))
t = eng.last_trace
print("\\nTRACE", t["trace_id"])
print("access filters:", t["access_filters"])
display(pd.DataFrame(t["retrieval"]["chunks"]))
print("evidence gate:", {k: t["evidence_gate"][k] for k in ("score", "threshold", "passed", "chunk_id")})
print("latency ms:", t["latency_ms"])
print("\\nprompt sent to the model:\\n", t["prompt"][1]["content"][:900], "...")
""")

nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}})
out = ROOT / "notebooks" / "experiments.ipynb"
nbf.write(nb, out)
print("wrote", out)
