"""Run the eval suite and fail (exit 1) if any metric misses its threshold or
any permission leak is detected.

    python evals/run_evals.py                 # run, print table, write results
    python evals/run_evals.py --ci            # same, exit code 1 on failure
    python evals/run_evals.py --mode keyword  # retrieval ablation

Writes evals/results/latest.json, evals/results/metrics.md and
evals/results/per_question.csv.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evals import metrics as M  # noqa: E402
from qa_engine import QAEngine  # noqa: E402
from rag_pipeline import DEFAULT_INDEX, ROLES  # noqa: E402

EVAL_DIR = ROOT / "evals"
STAGES = ["embed_query_ms", "semantic_search_ms", "keyword_search_ms", "fusion_ms",
          "evidence_gate_ms", "generation_ms", "total_ms"]


def load_questions(path=EVAL_DIR / "eval_questions.json"):
    return json.loads(Path(path).read_text())


RULES_PATH = ROOT / "data" / "access_rules.json"


@lru_cache(maxsize=None)
def _rules() -> dict:
    return json.loads(RULES_PATH.read_text())


def forbidden_docs(engine: QAEngine, role: str) -> set[str]:
    """Ground truth comes from data/access_rules.json, NOT from the index under test,
    so a bug in ingestion (e.g. defaulting undeclared docs to public) is still caught.
    A file with no rule is forbidden to every role."""
    rules = _rules()
    out = set()
    for c in engine.retriever.chunks:
        rule = rules.get(c["meta"]["source_file"])
        if rule is None or role not in rule.get("allowed_roles", []):
            out.add(c["doc_id"])
    return out


def leak_checks(engine, question, role, trace, result, forbidden, forbidden_shingles) -> list[str]:
    """Return a list of leak descriptions (empty = no leak) for one answered question."""
    leaks = []
    for c in trace["retrieval"]["chunks"]:
        if c["doc_id"] in forbidden:
            leaks.append(f"retrieval:{c['chunk_id']}")
    for c in result["citations"]:
        if c["doc_id"] in forbidden:
            leaks.append(f"citation:{c['chunk_id']}")
    prompt_text = json.dumps(trace["prompt"] or "")
    for name, text in (("prompt", prompt_text), ("answer", result["answer"])):
        if M.shingles(text) & forbidden_shingles:
            leaks.append(f"{name}:restricted text")
    return leaks


def probe_sweep(engine: QAEngine, questions) -> tuple[int, list[str]]:
    """Ask every doc title and every eval question as every role, in all three
    retrieval modes, and check no forbidden chunk is ever returned."""
    titles = sorted({c["meta"]["title"] for c in engine.retriever.chunks})
    probes = titles + [q["question"] for q in questions]
    checks, leaks = 0, []
    for role in ROLES:
        forb = forbidden_docs(engine, role)
        for p in probes:
            for mode in ("hybrid", "semantic", "keyword"):
                try:
                    hits = engine.retriever.search(p, role, k=20, mode=mode)
                except PermissionError as e:          # defence-in-depth tripped = a leak
                    leaks.append(f"probe:{role}:{mode}:{e}")
                    continue
                for r in hits:
                    checks += 1
                    if r.doc_id in forb:
                        leaks.append(f"probe:{role}:{mode}:{r.chunk_id}")
    return checks, leaks


def run_suite(engine: QAEngine, questions, k: int = 5, sweep: bool = True) -> dict:
    chunk_text = {c["chunk_id"]: c["text"] for c in engine.retriever.chunks}
    rows, lat = [], {s: [] for s in STAGES}
    leak_items, leak_checks_n = [], 0
    shingle_cache: dict[str, set] = {}

    for q in questions:
        role = q["user_role"]
        try:
            res = engine.answer(q["question"], role)
            tr = engine.last_trace
        except PermissionError as e:                  # retriever's own guard tripped
            leak_items.append(f"{q['id']}:guard:{e}")
            res = {"answer": M.REFUSAL, "citations": [], "grounded": False, "trace_id": None}
            tr = {"latency_ms": {}, "retrieval": {"chunks": []}, "prompt": None}
        for s in STAGES:
            if s in tr["latency_ms"]:
                lat[s].append(tr["latency_ms"][s])
        forb = forbidden_docs(engine, role)
        if role not in shingle_cache:
            shingle_cache[role] = set().union(*[M.shingles(c["body"]) for c in engine.retriever.chunks
                                                if c["doc_id"] in forb]) if forb else set()
        leaks = leak_checks(engine, q["question"], role, tr, res, forb, shingle_cache[role])
        leak_checks_n += 1
        leak_items += [f"{q['id']}:{l}" for l in leaks]

        retrieved_docs = [c["doc_id"] for c in tr["retrieval"]["chunks"]]
        cited_docs = [c["doc_id"] for c in res["citations"]]
        row = {"id": q["id"], "type": q["type"], "role": role, "question": q["question"],
               "answer": res["answer"], "cited": ";".join(c["chunk_id"] for c in res["citations"]),
               "retrieved": ";".join(retrieved_docs), "trace_id": res["trace_id"],
               "leak": ";".join(leaks)}
        if q["type"] == "answerable":
            row["recall"] = M.recall_at_k(retrieved_docs, q["expected_doc_ids"], k)
            row["rr"] = M.reciprocal_rank(retrieved_docs, q["expected_doc_ids"])
            row["correct"] = (not M.is_refusal(res["answer"])) and M.contains_expected(res["answer"], q["expected_answer_contains"])
            row["citation_ok"] = bool(cited_docs) and all(d in q["expected_doc_ids"] for d in cited_docs)
        else:
            row["correct"] = M.is_refusal(res["answer"])
            row["citation_ok"] = not cited_docs
        if res["grounded"]:
            ok, n = M.faithfulness(res["answer"], res["citations"], chunk_text)
            row["faithful_sents"], row["total_sents"] = ok, n
        rows.append(row)

    probe_n, probe_leaks = probe_sweep(engine, questions) if sweep else (0, [])
    leak_items += probe_leaks
    total_checks = leak_checks_n + probe_n

    ans = [r for r in rows if r["type"] == "answerable"]
    neg = [r for r in rows if r["type"] != "answerable"]
    fs = sum(r.get("faithful_sents", 0) for r in rows)
    ft = sum(r.get("total_sents", 0) for r in rows)
    m = {
        "n_questions": len(rows), "n_answerable": len(ans), "n_permission_traps": sum(r["type"] == "permission_trap" for r in rows),
        "n_unanswerable": sum(r["type"] == "unanswerable" for r in rows),
        "recall_at_5": sum(r["recall"] for r in ans) / len(ans),
        "mrr": sum(r["rr"] for r in ans) / len(ans),
        "answer_correctness": sum(r["correct"] for r in rows) / len(rows),
        "answerable_correctness": sum(r["correct"] for r in ans) / len(ans),
        "refusal_accuracy": sum(r["correct"] for r in neg) / len(neg),
        "citation_accuracy": sum(r["citation_ok"] for r in rows) / len(rows),
        "faithfulness": fs / ft if ft else 1.0,
        "permission_leaks": len(leak_items),
        "permission_leak_checks": total_checks,
        "permission_leak_rate": len(leak_items) / total_checks if total_checks else 0.0,
        "latency_ms": {s: {"p50": round(M.percentile(v, 50), 2), "p95": round(M.percentile(v, 95), 2)}
                       for s, v in lat.items() if v},
    }
    m["latency_p95_total_ms"] = m["latency_ms"]["total_ms"]["p95"]
    return {"metrics": m, "rows": rows, "leaks": leak_items,
            "config": {"generator": engine.backend, "model": engine.model if engine.backend == "openrouter" else "extractive-v1",
                       "retrieval_mode": engine.mode, "k": engine.k,
                       "embed_backend": engine.retriever.manifest["embed_backend"],
                       "embed_model": engine.retriever.manifest["embed_model"],
                       "chunking": engine.retriever.manifest["chunking"]}}


def check_thresholds(m: dict, backend: str, thresholds: dict) -> list[str]:
    fails = []
    for name, rule in thresholds.items():
        val = m[name]
        if "min" in rule and val < rule["min"]:
            fails.append(f"{name}={val:.3f} < min {rule['min']}")
        if "max" in rule:
            mx = rule["max"][backend] if isinstance(rule["max"], dict) else rule["max"]
            if val > mx:
                fails.append(f"{name}={val:.3f} > max {mx}")
    if m["permission_leaks"]:
        fails.append(f"{m['permission_leaks']} permission leak(s) detected")
    return list(dict.fromkeys(fails))


def metrics_table(out: dict, thresholds: dict) -> str:
    m, cfg = out["metrics"], out["config"]

    def thr(name):
        r = thresholds.get(name, {})
        if "min" in r:
            return f">= {r['min']}"
        if "max" in r:
            mx = r["max"][cfg["generator"]] if isinstance(r["max"], dict) else r["max"]
            return f"<= {mx}"
        return ""

    lines = [
        f"Config: generator={cfg['generator']} ({cfg['model']}), embeddings={cfg['embed_backend']} ({cfg['embed_model']}), "
        f"chunking={cfg['chunking']}, retrieval={cfg['retrieval_mode']}, K={cfg['k']}",
        f"Questions: {m['n_questions']} ({m['n_answerable']} answerable, {m['n_permission_traps']} permission traps, "
        f"{m['n_unanswerable']} unanswerable)", "",
        "| Metric | Value | Threshold |", "|---|---|---|",
        f"| Recall@5 | {m['recall_at_5']:.3f} | {thr('recall_at_5')} |",
        f"| MRR | {m['mrr']:.3f} | {thr('mrr')} |",
        f"| Answer correctness (all questions) | {m['answer_correctness']:.3f} | {thr('answer_correctness')} |",
        f"| - answerable questions | {m['answerable_correctness']:.3f} | |",
        f"| - refusals (traps + unanswerable) | {m['refusal_accuracy']:.3f} | {thr('refusal_accuracy')} |",
        f"| Citation accuracy | {m['citation_accuracy']:.3f} | {thr('citation_accuracy')} |",
        f"| Faithfulness | {m['faithfulness']:.3f} | {thr('faithfulness')} |",
        f"| Permission leak rate | {m['permission_leak_rate']:.4f} ({m['permission_leaks']} / {m['permission_leak_checks']} checks) | {thr('permission_leak_rate')} |",
        f"| Latency p50 / p95, end to end (ms) | {m['latency_ms']['total_ms']['p50']} / {m['latency_ms']['total_ms']['p95']} | p95 {thr('latency_p95_total_ms')} |",
        "", "| Stage | p50 ms | p95 ms |", "|---|---|---|",
    ]
    for s, v in m["latency_ms"].items():
        lines.append(f"| {s.replace('_ms', '')} | {v['p50']} | {v['p95']} |")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ci", action="store_true", help="exit 1 when a threshold fails")
    ap.add_argument("--index", default=str(DEFAULT_INDEX))
    ap.add_argument("--mode", default="hybrid", choices=["hybrid", "semantic", "keyword"])
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--backend", choices=["openrouter", "extractive"])
    ap.add_argument("--questions", default=str(EVAL_DIR / "eval_questions.json"))
    ap.add_argument("--out-prefix", default="", help="prefix for result files, e.g. holdout_")
    ap.add_argument("--no-sweep", action="store_true", help="skip the role x probe leak sweep")
    args = ap.parse_args()

    engine = QAEngine(args.index, backend=args.backend, k=args.k, mode=args.mode)
    questions = load_questions(args.questions)
    out = run_suite(engine, questions, k=5, sweep=not args.no_sweep)
    thresholds = json.loads((EVAL_DIR / "thresholds.json").read_text())
    fails = check_thresholds(out["metrics"], engine.backend, thresholds)
    out["failures"] = fails

    res_dir = EVAL_DIR / "results"
    res_dir.mkdir(exist_ok=True)
    (res_dir / f"{args.out_prefix}latest.json").write_text(json.dumps(out, indent=2, default=str))
    table = metrics_table(out, thresholds)
    (res_dir / f"{args.out_prefix}metrics.md").write_text("# Eval results\n\n" + table + "\n")
    with open(res_dir / f"{args.out_prefix}per_question.csv", "w", newline="") as f:
        cols = ["id", "type", "role", "question", "answer", "correct", "citation_ok", "recall", "rr",
                "cited", "retrieved", "leak", "trace_id"]
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(out["rows"])

    print(table)
    wrong = [r for r in out["rows"] if not r["correct"] or not r["citation_ok"]]
    if wrong:
        print("\nQuestions that failed correctness or citation checks:")
        for r in wrong:
            print(f"  {r['id']} [{r['role']}] {r['question']}\n      -> {r['answer']}  (trace {r['trace_id']})")
    if out["leaks"]:
        print("\nPERMISSION LEAKS:")
        for l in out["leaks"][:50]:
            print("  " + l)
    if fails:
        print("\nFAILED THRESHOLDS:\n  " + "\n  ".join(fails))
        if args.ci:
            sys.exit(1)
    else:
        print("\nAll thresholds passed.")


if __name__ == "__main__":
    main()
