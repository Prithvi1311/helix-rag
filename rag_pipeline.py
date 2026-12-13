"""rag_pipeline.py - turn a folder of company documents into a searchable,
access-controlled index, and run permission-aware hybrid search over it.

    python rag_pipeline.py ingest                       # build ./index from data/docs
    python rag_pipeline.py ingest --chunking fixed      # fixed-size baseline
    python rag_pipeline.py search "meal limit" --role intern

Pipeline
    load (fs_tools) -> structure-aware chunking (heading path attached)
    -> metadata + access rules (default: most restrictive)
    -> embeddings -> ChromaDB (vectors + metadata)
    -> BM25 keyword index over the same chunks
Query
    role filter is applied INSIDE both searches (Chroma `where` clause and a
    role-scoped BM25 index), then semantic + keyword ranks are fused with
    reciprocal rank fusion (RRF) and the top K=5 chunks are returned.
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import fs_tools

log = logging.getLogger("rag_pipeline")

ROOT = Path(__file__).resolve().parent
DEFAULT_DOCS = ROOT / "data" / "docs"
DEFAULT_RULES = ROOT / "data" / "access_rules.json"
DEFAULT_INDEX = ROOT / "index"

ROLES = ["intern", "employee", "engineer", "hr_manager", "finance_manager",
         "legal_counsel", "it_admin", "exec"]
SENSITIVITY_LEVELS = ["public", "internal", "confidential", "restricted"]
TOP_K = 5
CANDIDATES = 20          # depth of each ranked list before fusion
RRF_K = 60               # standard RRF constant
MAX_CHUNK_CHARS = 1200   # soft cap for a structural chunk
COLLECTION = "helix_docs"

# --------------------------------------------------------------------------- text utils
STOPWORDS = set("""a an the and or of to in on for at by with from is are was were be been being
do does did can could should would may might must will shall i me my we our you your he she it its
they them their this that these those what which who whom how when where why there here as if than
then so not no yes into about over under per any all each every some much many more most other
up down out off again further once only own same too very just also get got have has had often""".split())


try:
    from nltk.stem import PorterStemmer   # pure python, needs no corpus download
    _stem = PorterStemmer().stem
except ImportError:                        # tiny fallback stemmer
    def _stem(t: str) -> str:
        for suf in ("ies", "ing", "ed", "ly", "s"):
            if len(t) > len(suf) + 2 and t.endswith(suf) and not t.endswith("ss"):
                return t[: -len(suf)] + ("y" if suf == "ies" else "")
        return t


def tokenize(text: str) -> list[str]:
    """Lowercase, keep numbers like 48.2 / 3,000 / us-east-1 parts, drop stopwords, stem."""
    toks = re.findall(r"[a-z0-9]+(?:[.,][0-9]+)*", text.lower().replace("$", " "))
    out = []
    for t in toks:
        t = re.sub(r"(?<=\d),(?=\d)", "", t)
        if t in STOPWORDS:
            continue
        out.append(t if any(c.isdigit() for c in t) else _stem(t))
    return out


# --------------------------------------------------------------------------- access rules
def load_access_rules(path: Path) -> dict:
    return json.loads(Path(path).read_text()) if Path(path).exists() else {}


def resolve_access(filename: str, rules: dict) -> dict:
    """Return the access metadata for a file.

    A document with no declared rule (or a rule missing fields) defaults to the
    MOST restrictive setting: sensitivity=restricted, allowed_roles=[] (nobody).
    """
    rule = rules.get(filename)
    doc_id = Path(filename).stem
    if rule is None:
        log.warning("No access rule for %s -> defaulting to restricted / no roles", filename)
        return {"doc_id": doc_id, "title": doc_id.replace("_", " ").title(), "department": "Unknown",
                "sensitivity": "restricted", "allowed_roles": [], "last_updated": "",
                "access_declared": False}
    sens = rule.get("sensitivity")
    return {
        "doc_id": rule.get("doc_id", doc_id),
        "title": rule.get("title", doc_id),
        "department": rule.get("department", "Unknown"),
        "sensitivity": sens if sens in SENSITIVITY_LEVELS else "restricted",
        "allowed_roles": [r for r in rule.get("allowed_roles", []) if r in ROLES],
        "last_updated": rule.get("last_updated", ""),
        "access_declared": True,
    }


# --------------------------------------------------------------------------- chunking
@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    text: str                     # text that is indexed (heading path + body)
    body: str                     # body only, used for citation excerpts
    heading_path: str
    meta: dict = field(default_factory=dict)


def structure_chunks(blocks: list[dict], title: str) -> list[tuple[str, str]]:
    """Group blocks into sections by heading; never split a table.

    Returns (heading_path, body) pairs. A section that exceeds MAX_CHUNK_CHARS
    is split at block boundaries, each part keeping the same heading path.
    """
    stack: list[tuple[int, str]] = []
    sections: list[tuple[str, list[str]]] = []
    current: list[str] = []

    def path():
        names = [t for _, t in stack]
        if not names or names[0] != title:
            names = [title] + names
        return " > ".join(names)

    def close():
        if current:
            sections.append((path(), list(current)))
            current.clear()

    for b in blocks:
        if b["type"] == "heading":
            close()
            while stack and stack[-1][0] >= b["level"]:
                stack.pop()
            stack.append((b["level"], b["text"]))
        else:
            current.append(b["text"])
    close()

    out = []
    for hp, parts in sections:
        buf: list[str] = []
        for part in parts:
            if buf and sum(len(x) for x in buf) + len(part) > MAX_CHUNK_CHARS:
                out.append((hp, "\n\n".join(buf)))
                buf = []
            buf.append(part)                      # a table is one part -> stays whole
        if buf:
            out.append((hp, "\n\n".join(buf)))
    return out


def fixed_chunks(blocks: list[dict], title: str, size: int = 400, overlap: int = 80) -> list[tuple[str, str]]:
    """Baseline: fixed character windows over the flattened text (no structure)."""
    text = "\n".join(b["text"] for b in blocks)
    out, start = [], 0
    while start < len(text):
        out.append((title, text[start:start + size]))
        if start + size >= len(text):
            break
        start += size - overlap
    return out


def build_chunks(docs_dir: Path, rules: dict, chunking: str = "structure") -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in fs_tools.list_files(str(docs_dir)):
        fname = Path(path).name
        access = resolve_access(fname, rules)
        blocks = fs_tools.load_document(path)
        title = access["title"]
        pieces = structure_chunks(blocks, title) if chunking == "structure" else fixed_chunks(blocks, title)
        for i, (hp, body) in enumerate(pieces):
            meta = {
                "doc_id": access["doc_id"], "title": title, "department": access["department"],
                "sensitivity": access["sensitivity"], "allowed_roles": ",".join(access["allowed_roles"]),
                "last_updated": access["last_updated"], "heading_path": hp,
                "source_file": fname, "chunk_index": i, "access_declared": access["access_declared"],
            }
            # one boolean per role so Chroma can filter with a plain equality
            for r in ROLES:
                meta[f"role_{r}"] = r in access["allowed_roles"]
            chunks.append(Chunk(f"{access['doc_id']}:{i}", access["doc_id"], f"{hp}\n{body}", body, hp, meta))
    return chunks


# --------------------------------------------------------------------------- embeddings
class Embedder:
    """Embedding backends.

    st   - sentence-transformers (default model all-MiniLM-L6-v2, HuggingFace)
    openai - OpenAI embeddings API (text-embedding-3-small), needs OPENAI_API_KEY
    lsa  - offline fallback: TF-IDF + truncated SVD (latent semantic analysis)
           fitted on the corpus. Used when no model can be downloaded.
    auto - st if it loads, else lsa
    """

    def __init__(self, backend: str = "auto", index_dir: Path = DEFAULT_INDEX):
        self.index_dir = Path(index_dir)
        self.backend = backend
        self.model_name = ""
        self._model = None
        if backend == "auto":
            self.backend = "st"
            try:
                self._load_st()
            except Exception as e:  # noqa: BLE001
                log.warning("sentence-transformers unavailable (%s); using offline LSA embeddings", e)
                self.backend = "lsa"
        elif backend == "st":
            self._load_st()

    def _load_st(self):
        from sentence_transformers import SentenceTransformer
        self.model_name = os.getenv("EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
        self._model = SentenceTransformer(self.model_name)

    # LSA is fitted at ingest time and persisted
    def fit(self, texts: list[str]):
        if self.backend != "lsa":
            return
        import joblib
        from sklearn.decomposition import TruncatedSVD
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.pipeline import make_pipeline
        import rag_pipeline as _rp          # pickle a module-level reference, not __main__
        dims = min(int(os.getenv("LSA_DIMS", "64")), len(texts) - 1)
        self._model = make_pipeline(
            TfidfVectorizer(tokenizer=_rp.tokenize, lowercase=False, token_pattern=None, ngram_range=(1, 2),
                            sublinear_tf=True),
            TruncatedSVD(n_components=dims, random_state=42))
        self._model.fit(texts)
        self.model_name = f"lsa-tfidf-svd-{dims}"
        self.index_dir.mkdir(parents=True, exist_ok=True)
        joblib.dump(self._model, self.index_dir / "lsa.joblib")

    def load_fitted(self):
        if self.backend == "lsa" and self._model is None:
            import joblib
            self._model = joblib.load(self.index_dir / "lsa.joblib")
            self.model_name = "lsa-tfidf-svd"

    def embed(self, texts: list[str]) -> np.ndarray:
        if self.backend == "st":
            v = self._model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
            return np.asarray(v, dtype=np.float32)
        if self.backend == "openai":
            from openai import OpenAI
            model = os.getenv("EMBED_MODEL", "text-embedding-3-small")
            self.model_name = model
            data = OpenAI().embeddings.create(model=model, input=texts).data
            v = np.array([d.embedding for d in data], dtype=np.float32)
        else:
            self.load_fitted()
            v = np.asarray(self._model.transform(texts), dtype=np.float32)
        n = np.linalg.norm(v, axis=1, keepdims=True)
        return v / np.where(n == 0, 1, n)


# --------------------------------------------------------------------------- BM25
class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs = docs
        self.N = len(docs)
        self.avgdl = sum(map(len, docs)) / max(self.N, 1)
        df: dict[str, int] = {}
        for d in docs:
            for t in set(d):
                df[t] = df.get(t, 0) + 1
        self.idf = {t: math.log(1 + (self.N - n + 0.5) / (n + 0.5)) for t, n in df.items()}
        self.tf = [{t: d.count(t) for t in set(d)} for d in docs]

    def scores(self, q: list[str]) -> np.ndarray:
        s = np.zeros(self.N)
        for i, (tf, d) in enumerate(zip(self.tf, self.docs)):
            dl = len(d)
            for t in q:
                if t in tf:
                    f = tf[t]
                    s[i] += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
        return s


# --------------------------------------------------------------------------- index build
def ingest(docs_dir=DEFAULT_DOCS, rules_path=DEFAULT_RULES, index_dir=DEFAULT_INDEX,
           chunking="structure", embed_backend=None) -> dict:
    import chromadb
    t0 = time.perf_counter()
    index_dir = Path(index_dir)
    index_dir.mkdir(parents=True, exist_ok=True)
    rules = load_access_rules(rules_path)
    chunks = build_chunks(Path(docs_dir), rules, chunking)

    emb = Embedder(embed_backend or os.getenv("EMBED_BACKEND", "auto"), index_dir)
    emb.fit([c.text for c in chunks])
    vectors = emb.embed([c.text for c in chunks])

    client = chromadb.PersistentClient(path=str(index_dir / "chroma"))
    try:
        client.delete_collection(COLLECTION)
    except Exception:  # noqa: BLE001
        pass
    col = client.create_collection(COLLECTION, metadata={"hnsw:space": "cosine"}, embedding_function=None)
    col.add(ids=[c.chunk_id for c in chunks], documents=[c.text for c in chunks],
            embeddings=vectors.tolist(), metadatas=[c.meta for c in chunks])

    with open(index_dir / "chunks.jsonl", "w") as f:
        for c in chunks:
            f.write(json.dumps({"chunk_id": c.chunk_id, "doc_id": c.doc_id, "text": c.text, "body": c.body,
                                "heading_path": c.heading_path, "meta": c.meta}) + "\n")
    manifest = {
        "chunking": chunking, "embed_backend": emb.backend, "embed_model": emb.model_name,
        "documents": len({c.doc_id for c in chunks}), "chunks": len(chunks),
        "undeclared_access": sorted({c.doc_id for c in chunks if not c.meta["access_declared"]}),
        "seconds": round(time.perf_counter() - t0, 2),
    }
    (index_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


# --------------------------------------------------------------------------- retrieval
@dataclass
class Retrieved:
    chunk_id: str
    doc_id: str
    title: str
    heading_path: str
    text: str
    body: str
    meta: dict
    semantic_score: float | None
    keyword_score: float | None
    semantic_rank: int | None
    keyword_rank: int | None
    fused_score: float

    def to_trace(self) -> dict:
        return {"chunk_id": self.chunk_id, "doc_id": self.doc_id, "heading_path": self.heading_path,
                "semantic_score": None if self.semantic_score is None else round(self.semantic_score, 4),
                "keyword_score": None if self.keyword_score is None else round(self.keyword_score, 4),
                "semantic_rank": self.semantic_rank, "keyword_rank": self.keyword_rank,
                "fused_score": round(self.fused_score, 5)}


def access_filter(role: str) -> dict:
    """The filter that is pushed into the vector query. Unknown roles match nothing."""
    return {f"role_{role}": True} if role in ROLES else {"role_none": True}


class Retriever:
    def __init__(self, index_dir=DEFAULT_INDEX):
        import chromadb
        self.index_dir = Path(index_dir)
        self.manifest = json.loads((self.index_dir / "manifest.json").read_text())
        self.embedder = Embedder(self.manifest["embed_backend"], self.index_dir)
        client = chromadb.PersistentClient(path=str(self.index_dir / "chroma"))
        self.col = client.get_collection(COLLECTION, embedding_function=None)
        self.chunks = [json.loads(l) for l in open(self.index_dir / "chunks.jsonl")]
        self.by_id = {c["chunk_id"]: c for c in self.chunks}
        self._bm25_by_role: dict[str, tuple[BM25, list[dict]]] = {}

    # ---- keyword index scoped to what the role may read (built lazily, cached)
    def _bm25_for(self, role: str):
        if role not in self._bm25_by_role:
            allowed = [c for c in self.chunks if c["meta"].get(f"role_{role}") is True]
            self._bm25_by_role[role] = (BM25([tokenize(c["text"]) for c in allowed]) if allowed else None, allowed)
        return self._bm25_by_role[role]

    def semantic(self, query: str, role: str, n: int = CANDIDATES, timings: dict | None = None):
        t = time.perf_counter()
        qv = self.embedder.embed([query])[0].tolist()
        if timings is not None:
            timings["embed_query_ms"] = (time.perf_counter() - t) * 1000
        t = time.perf_counter()
        res = self.col.query(query_embeddings=[qv], n_results=n, where=access_filter(role),
                             include=["distances"])
        if timings is not None:
            timings["semantic_search_ms"] = (time.perf_counter() - t) * 1000
        ids = res["ids"][0] if res["ids"] else []
        dists = res["distances"][0] if res["distances"] else []
        return [(cid, 1 - d) for cid, d in zip(ids, dists)]

    def keyword(self, query: str, role: str, n: int = CANDIDATES, timings: dict | None = None):
        t = time.perf_counter()
        bm, allowed = self._bm25_for(role)
        out = []
        if bm is not None:
            s = bm.scores(tokenize(query))
            order = np.argsort(-s)[:n]
            out = [(allowed[i]["chunk_id"], float(s[i])) for i in order if s[i] > 0]
        if timings is not None:
            timings["keyword_search_ms"] = (time.perf_counter() - t) * 1000
        return out

    def search(self, query: str, role: str, k: int = TOP_K, mode: str = "hybrid",
               timings: dict | None = None) -> list[Retrieved]:
        """mode: hybrid | semantic | keyword"""
        sem = self.semantic(query, role, timings=timings) if mode in ("hybrid", "semantic") else []
        kw = self.keyword(query, role, timings=timings) if mode in ("hybrid", "keyword") else []
        t = time.perf_counter()
        sem_rank = {cid: (r, s) for r, (cid, s) in enumerate(sem, 1)}
        kw_rank = {cid: (r, s) for r, (cid, s) in enumerate(kw, 1)}
        fused: dict[str, float] = {}
        for cid, (r, _) in sem_rank.items():
            fused[cid] = fused.get(cid, 0) + 1 / (RRF_K + r)
        for cid, (r, _) in kw_rank.items():
            fused[cid] = fused.get(cid, 0) + 1 / (RRF_K + r)
        top = sorted(fused.items(), key=lambda x: -x[1])[:k]
        out = []
        for cid, f in top:
            c = self.by_id[cid]
            # defence in depth: never return a chunk the role may not read
            if c["meta"].get(f"role_{role}") is not True:
                raise PermissionError(f"access filter bypassed for {cid}")
            out.append(Retrieved(cid, c["doc_id"], c["meta"]["title"], c["heading_path"], c["text"], c["body"],
                                 c["meta"], sem_rank.get(cid, (None, None))[1], kw_rank.get(cid, (None, None))[1],
                                 sem_rank.get(cid, (None, None))[0], kw_rank.get(cid, (None, None))[0], f))
        if timings is not None:
            timings["fusion_ms"] = (time.perf_counter() - t) * 1000
        return out


# --------------------------------------------------------------------------- CLI
def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ingest")
    a.add_argument("--docs", default=str(DEFAULT_DOCS))
    a.add_argument("--rules", default=str(DEFAULT_RULES))
    a.add_argument("--index", default=str(DEFAULT_INDEX))
    a.add_argument("--chunking", choices=["structure", "fixed"], default="structure")
    a.add_argument("--embed-backend", choices=["auto", "st", "openai", "lsa"], default=None)
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--role", required=True, choices=ROLES)
    s.add_argument("--mode", choices=["hybrid", "semantic", "keyword"], default="hybrid")
    s.add_argument("--index", default=str(DEFAULT_INDEX))
    args = ap.parse_args()
    if args.cmd == "ingest":
        print(json.dumps(ingest(args.docs, args.rules, args.index, args.chunking, args.embed_backend), indent=2))
    else:
        for r in Retriever(args.index).search(args.query, args.role, mode=args.mode):
            print(json.dumps(r.to_trace()))


if __name__ == "__main__":
    main()
