"""qa_engine.py - cited, permission-aware answers with one trace per answer.

    python qa_engine.py ask "What is the daily meal limit when travelling?" --role employee
    python qa_engine.py ask "What was Q3 revenue?" --role intern
    python qa_engine.py trace tr_8f3a21c0d4

Flow for one question
    1. retrieval   : hybrid search with the role filter applied INSIDE the query
    2. evidence gate: refuse early if no retrieved chunk covers the question
    3. prompt      : numbered passages + strict citation instructions
    4. generation  : LLM via OpenRouter (LLM_BACKEND=openrouter) or the
                     deterministic extractive generator (LLM_BACKEND=extractive,
                     default when no API key is set - used in CI)
    5. citation check: every sentence must cite a passage; uncited sentences are
                     dropped, and an answer with no valid citation becomes a refusal
    6. trace       : written to traces/traces.jsonl, trace_id returned
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from rag_pipeline import DEFAULT_INDEX, ROLES, TOP_K, Retriever, access_filter, tokenize

ROOT = Path(__file__).resolve().parent
REFUSAL = "I don't have enough information to answer that."
TRACE_DIR = Path(os.getenv("TRACE_DIR", ROOT / "traces"))

# Evidence gate settings
GATE_MIN_COVERAGE = 0.05        # idf-weighted share of question terms found in one chunk
UNIT_WEIGHT = 0.6              # sentence vs whole-chunk coverage in the answer score
OOV_WEIGHT = 2.0               # weight multiplier for question terms unseen in the role's corpus
STRICT_IDENTIFIERS = True      # terms with digits (q3, 2027, l3) must match exactly - see notebook, "failure"

SYSTEM_PROMPT = f"""You answer questions about Helix Data Corp using ONLY the numbered passages provided.
Rules:
- Every sentence in your answer must end with a citation like [1] or [2] naming the passage that supports it.
- Use only facts stated in the passages. Do not use outside knowledge, and do not guess.
- If the passages do not contain the answer, reply with exactly: {REFUSAL}
- Do not mention passages, documents or topics that are not needed for the answer.
- Keep the answer to one to three sentences."""


# --------------------------------------------------------------------------- helpers
def split_units(body: str) -> list[str]:
    """Split a chunk body into answerable units: sentences, list items, table rows."""
    units = []
    for block in re.split(r"\n\s*\n", body):
        lines = [l.strip() for l in block.splitlines() if l.strip()]
        if lines and lines[0].startswith("|"):
            header = [c.strip() for c in lines[0].strip("|").split("|")]
            for row in lines[2:]:
                cells = [c.strip() for c in row.strip("|").split("|")]
                units.append("; ".join(f"{h}: {c}" for h, c in zip(header, cells)) + ".")
            continue
        para: list[str] = []
        for l in lines + [None]:
            if l is None or re.match(r"^(\d+\.|-)\s+", l):       # list item = own unit
                if para:
                    units += [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", " ".join(para)) if len(s) > 3]
                    para = []
                if l is not None:
                    units.append(re.sub(r"^(\d+\.|-)\s+", "", l))
            else:
                para.append(l)
    return units


QUANTITY_Q = re.compile(r"^\s*how (many|much|long|often|quickly|soon)\b|\b(limit|cap|stipend|budget|amount|"
                        r"minimum|maximum|length|percentage|margin|revenue|reserve|port|range|price|"
                        r"term|match|share)\b", re.I)


def load_synonyms(path=ROOT / "data" / "synonyms.json") -> dict[str, set[str]]:
    syn: dict[str, set[str]] = {}
    if Path(path).exists():
        for group in json.loads(Path(path).read_text())["groups"]:
            stems = {t for w in group for t in tokenize(w)}
            for t in stems:
                syn.setdefault(t, set()).update(stems - {t})
    return syn


SYNONYMS = load_synonyms()


def is_identifier(t: str) -> bool:
    """Identifier-like tokens name a specific thing (q3, l3, fy2027, sev2, 2027).
    Plain small numbers ("4 hour flight") are values, not identifiers."""
    return bool(re.fullmatch(r"(?=[a-z0-9.]*[a-z])(?=[a-z0-9.]*\d)[a-z0-9.]+|(19|20)\d\d", t))


class QAEngine:
    def __init__(self, index_dir=DEFAULT_INDEX, backend: str | None = None, model: str | None = None,
                 k: int = TOP_K, mode: str = "hybrid", write_traces: bool = True,
                 gate_min_coverage: float = GATE_MIN_COVERAGE, strict_identifiers: bool = STRICT_IDENTIFIERS,
                 oov_weight: float = OOV_WEIGHT, unit_weight: float = UNIT_WEIGHT):
        self.retriever = Retriever(index_dir)
        default_backend = "openrouter" if os.getenv("OPENROUTER_API_KEY") else "extractive"
        self.backend = backend or os.getenv("LLM_BACKEND", default_backend)
        self.model = model or os.getenv("LLM_MODEL", "openai/gpt-4o-mini")
        self.k, self.mode = k, mode
        self.write_traces = write_traces
        self.gate_min_coverage = gate_min_coverage
        self.strict_identifiers = strict_identifiers
        self.oov_weight, self.unit_weight = oov_weight, unit_weight
        self._client = None

    # ---------------------------------------------------------------- evidence gate
    def _idf(self, role):
        bm, _ = self.retriever._bm25_for(role)
        return (bm.idf if bm else {}), (max(bm.idf.values()) if bm and bm.idf else 1.0)

    def coverage(self, question: str, text: str, role: str) -> tuple[float, list[str]]:
        """idf-weighted share of question terms (or their synonyms) present in text,
        plus the identifier-like terms (containing digits) that are missing."""
        idf, max_idf = self._idf(role)
        q = list(dict.fromkeys(tokenize(question)))
        if not q:
            return 0.0, []
        have = set(tokenize(text))
        present = {t for t in q if t in have or SYNONYMS.get(t, set()) & have}
        # a term that (with its synonyms) appears nowhere the role can read is what the
        # question is really about ("pet insurance", "SSO vendor"): weight it double
        w = {t: idf.get(t) or (max_idf if SYNONYMS.get(t, set()) & idf.keys() else self.oov_weight * max_idf)
             for t in q}
        cov = sum(w[t] for t in present) / sum(w.values())
        return cov, [t for t in q if is_identifier(t) and t not in have]

    def best_unit(self, question: str, retrieved, role: str) -> dict:
        """Score every sentence / list item / table row of the retrieved chunks.

        Constraints that turn a weak match into "no evidence":
          * identifiers in the question (q3, 2027, l3) must appear verbatim
          * quantity questions (how much / how many / limit / ...) need a number
        """
        wants_number = bool(QUANTITY_Q.search(question))
        best = {"score": 0.0, "unit": None, "ref": None, "chunk_id": None,
                "missing_identifiers": [], "wants_number": wants_number}
        rejected_ids: list[str] = []
        for i, r in enumerate(retrieved, 1):
            # identifiers and topic are judged on the whole chunk (title + heading path + body),
            # the specific answer on the sentence; the score blends both
            chunk_cov, missing = self.coverage(question, r.text, role)
            if self.strict_identifiers and missing:
                rejected_ids += missing
                continue
            heading = r.heading_path.split(" > ")[-1]
            for u in split_units(r.body):
                if wants_number and not re.search(r"\d", u):
                    continue
                unit_cov, _ = self.coverage(question, f"{heading} {u}", role)
                score = self.unit_weight * unit_cov + (1 - self.unit_weight) * chunk_cov + 0.01 * (len(retrieved) - i)
                if score > best["score"]:
                    best.update(score=round(score, 3), unit=u, ref=i, chunk_id=r.chunk_id)
        best["missing_identifiers"] = sorted(set(rejected_ids))
        return best

    def gate(self, question, role, retrieved) -> dict:
        b = self.best_unit(question, retrieved, role) if retrieved else {"score": 0.0, "unit": None}
        out = {k: v for k, v in b.items() if k != "unit"}
        out["best_unit"] = b.get("unit")
        out["threshold"] = self.gate_min_coverage
        out["passed"] = bool(retrieved) and b["unit"] is not None and b["score"] >= self.gate_min_coverage
        return out

    # ---------------------------------------------------------------- prompt + generation
    @staticmethod
    def build_prompt(question, retrieved) -> list[dict]:
        passages = "\n\n".join(
            f"[{i}] doc_id={r.doc_id} | {r.heading_path}\n{r.body}" for i, r in enumerate(retrieved, 1))
        user = f"Passages:\n{passages}\n\nQuestion: {question}\nAnswer (cite every sentence):"
        return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]

    def _generate_llm(self, messages) -> str:
        if self._client is None:
            from openai import OpenAI
            self._client = OpenAI(base_url=os.getenv("OPENAI_BASE_URL", "https://openrouter.ai/api/v1"),
                                  api_key=os.getenv("OPENROUTER_API_KEY") or os.getenv("OPENAI_API_KEY"))
        resp = self._client.chat.completions.create(model=self.model, messages=messages, temperature=0,
                                                    max_tokens=300)
        return (resp.choices[0].message.content or "").strip()

    def _generate_extractive(self, question, retrieved, role) -> str:
        """Deterministic generator: return the best-supported sentence / table row, cited."""
        b = self.best_unit(question, retrieved, role)
        if b["unit"] is None or b["score"] < self.gate_min_coverage:
            return REFUSAL
        return f"{b['unit'].rstrip('.')} [{b['ref']}]."

    # ---------------------------------------------------------------- citation check
    @staticmethod
    def attach_citations(answer: str, retrieved) -> tuple[str, list[dict]]:
        if not answer or REFUSAL.lower().rstrip(".") in answer.lower():
            return REFUSAL, []
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", answer) if s.strip()]
        kept = []
        for s in sentences:
            refs = [int(n) for n in re.findall(r"\[(\d+)\]", s) if 1 <= int(n) <= len(retrieved)]
            if refs:
                kept.append((s, refs))
        if not kept:
            return REFUSAL, []
        order: list[int] = []
        for _, refs in kept:
            for n in refs:
                if n not in order:
                    order.append(n)
        remap = {old: new for new, old in enumerate(order, 1)}
        text = " ".join(re.sub(r"\[(\d+)\]", lambda m: f"[{remap.get(int(m.group(1)), '?')}]", s) for s, _ in kept)
        text = re.sub(r"\[\?\]", "", text).strip()
        cites = []
        for old in order:
            r = retrieved[old - 1]
            cites.append({"ref": remap[old], "doc_id": r.doc_id, "title": r.title, "chunk_id": r.chunk_id,
                          "excerpt": r.body[:300] + ("..." if len(r.body) > 300 else "")})
        return text, cites

    # ---------------------------------------------------------------- main entry
    def answer(self, question: str, user_role: str) -> dict:
        t_start = time.perf_counter()
        trace_id = "tr_" + uuid.uuid4().hex[:10]
        timings: dict[str, float] = {}

        retrieved = [] if user_role not in ROLES else self.retriever.search(
            question, user_role, k=self.k, mode=self.mode, timings=timings)

        t = time.perf_counter()
        gate = self.gate(question, user_role, retrieved)
        timings["evidence_gate_ms"] = (time.perf_counter() - t) * 1000

        prompt, raw = None, None
        if gate["passed"]:
            prompt = self.build_prompt(question, retrieved)
            t = time.perf_counter()
            raw = (self._generate_llm(prompt) if self.backend == "openrouter"
                   else self._generate_extractive(question, retrieved, user_role))
            timings["generation_ms"] = (time.perf_counter() - t) * 1000
            answer, citations = self.attach_citations(raw, retrieved)
        else:
            answer, citations = REFUSAL, []
        timings["total_ms"] = (time.perf_counter() - t_start) * 1000

        result = {"question": question, "user_role": user_role, "answer": answer, "citations": citations,
                  "grounded": bool(citations), "trace_id": trace_id}

        trace = {
            "trace_id": trace_id, "timestamp": datetime.now(timezone.utc).isoformat(),
            "question": question, "user_role": user_role,
            "access_filters": {"vector_where": access_filter(user_role),
                               "keyword_scope": f"BM25 index built only from chunks with role_{user_role}=True",
                               "known_role": user_role in ROLES},
            "retrieval": {"mode": self.mode, "k": self.k, "chunks": [r.to_trace() for r in retrieved]},
            "evidence_gate": gate,
            "generator": {"backend": self.backend, "model": self.model if self.backend == "openrouter" else "extractive-v1"},
            "prompt": prompt, "raw_model_output": raw,
            "answer": answer, "citations": [{k: c[k] for k in ("ref", "doc_id", "chunk_id")} for c in citations],
            "grounded": result["grounded"],
            "latency_ms": {k: round(v, 2) for k, v in timings.items()},
        }
        self.last_trace = trace
        if self.write_traces:
            TRACE_DIR.mkdir(parents=True, exist_ok=True)
            with open(TRACE_DIR / "traces.jsonl", "a") as f:
                f.write(json.dumps(trace) + "\n")
        return result


def find_trace(trace_id: str) -> dict | None:
    p = TRACE_DIR / "traces.jsonl"
    if not p.exists():
        return None
    for line in open(p):
        t = json.loads(line)
        if t["trace_id"] == trace_id:
            return t
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ask")
    a.add_argument("question")
    a.add_argument("--role", required=True)
    a.add_argument("--backend", choices=["openrouter", "extractive"])
    a.add_argument("--show-trace", action="store_true")
    t = sub.add_parser("trace")
    t.add_argument("trace_id")
    args = ap.parse_args()
    if args.cmd == "ask":
        eng = QAEngine(backend=args.backend)
        print(json.dumps(eng.answer(args.question, args.role), indent=2))
        if args.show_trace:
            print(json.dumps(eng.last_trace, indent=2))
    else:
        tr = find_trace(args.trace_id)
        print(json.dumps(tr, indent=2) if tr else f"trace {args.trace_id} not found")


if __name__ == "__main__":
    main()
