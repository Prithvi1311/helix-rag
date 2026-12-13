"""Metric functions for the eval suite. Pure functions, no I/O."""
from __future__ import annotations

import re

import numpy as np

from rag_pipeline import tokenize

REFUSAL = "I don't have enough information to answer that."


def norm(s: str) -> str:
    s = s.lower().replace("’", "'")
    s = re.sub(r"(?<=\d),(?=\d{3})", "", s)          # 3,000 -> 3000
    return re.sub(r"\s+", " ", s)


def contains_expected(answer: str, groups: list[list[str]]) -> bool:
    """Every group must match; within a group any alternative is enough."""
    a = norm(answer)
    return all(any(norm(alt) in a for alt in g) for g in groups)


def is_refusal(answer: str) -> bool:
    return answer.strip() == REFUSAL


def reciprocal_rank(retrieved_doc_ids: list[str], expected: list[str]) -> float:
    seen = []
    for d in retrieved_doc_ids:            # collapse chunk list to doc ranking
        if d not in seen:
            seen.append(d)
    for i, d in enumerate(seen, 1):
        if d in expected:
            return 1.0 / i
    return 0.0


def recall_at_k(retrieved_doc_ids: list[str], expected: list[str], k: int) -> float:
    """Share of expected documents that appear among the top-k retrieved chunks."""
    top = set(retrieved_doc_ids[:k])
    return sum(1 for d in expected if d in top) / len(expected) if expected else 0.0


def sentence_support(sentence: str, cited_texts: list[str]) -> bool:
    """A claim is supported if every number in it and >=80% of its content words
    appear in the text of the passages it cites."""
    claim = re.sub(r"\[\d+\]", "", sentence)
    toks = tokenize(claim)
    if not toks:
        return True
    have = set(tokenize(" ".join(cited_texts)))
    nums = [t for t in toks if any(c.isdigit() for c in t)]
    if any(n not in have for n in nums):
        return False
    return sum(t in have for t in toks) / len(toks) >= 0.8


def faithfulness(answer: str, citations: list[dict], chunk_text: dict[str, str]) -> tuple[int, int]:
    """Return (supported_sentences, total_sentences) for one grounded answer."""
    by_ref = {c["ref"]: chunk_text.get(c["chunk_id"], "") for c in citations}
    sents = [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", answer) if s.strip()]
    ok = 0
    for s in sents:
        refs = [int(n) for n in re.findall(r"\[(\d+)\]", s)]
        texts = [by_ref[r] for r in refs if r in by_ref]
        ok += bool(texts) and sentence_support(s, texts)
    return ok, len(sents)


def shingles(text: str, n: int = 8) -> set[str]:
    w = re.findall(r"[a-z0-9$%.]+", text.lower())
    return {" ".join(w[i:i + n]) for i in range(max(0, len(w) - n + 1))}


def percentile(values: list[float], p: float) -> float:
    return float(np.percentile(values, p)) if values else 0.0
