"""Fast unit tests. Run after `python rag_pipeline.py ingest`:  python -m pytest -q"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402

import fs_tools  # noqa: E402
from qa_engine import REFUSAL, QAEngine, split_units  # noqa: E402
from rag_pipeline import ROLES, access_filter, resolve_access, structure_chunks  # noqa: E402


def test_undeclared_document_defaults_to_most_restrictive():
    acc = resolve_access("unknown_doc.md", rules={})
    assert acc["sensitivity"] == "restricted"
    assert acc["allowed_roles"] == []


def test_rule_with_bad_sensitivity_is_restricted():
    acc = resolve_access("x.md", {"x.md": {"sensitivity": "top-secret", "allowed_roles": ["exec", "ceo"]}})
    assert acc["sensitivity"] == "restricted"
    assert acc["allowed_roles"] == ["exec"]          # unknown roles are dropped


def test_unknown_role_matches_nothing():
    assert access_filter("hacker") == {"role_none": True}


def test_tables_are_never_split_and_heading_path_attached():
    blocks = fs_tools.load_document(str(ROOT / "data/docs/hr_travel_policy.md"))
    chunks = structure_chunks(blocks, "Travel and Expense Policy")
    table_chunks = [b for hp, b in chunks if "| Meals |" in b]
    assert len(table_chunks) == 1 and "| Ground transport |" in table_chunks[0]
    assert ("Travel and Expense Policy > Booking > Hotels" in [hp for hp, _ in chunks])


@pytest.mark.parametrize("path", ["fin_q3_2026_results.pdf", "hr_salary_bands.docx", "eng_oncall_policy.txt"])
def test_loaders_recover_headings(path):
    blocks = fs_tools.load_document(str(ROOT / "data/docs" / path))
    assert blocks[0]["type"] == "heading" and blocks[0]["level"] == 1
    assert any(b["type"] == "heading" and b["level"] == 2 for b in blocks)


def test_split_units_keeps_numbers_with_sentences():
    units = split_units("Connect on UDP port 51820. Your file is here.\n\n1. First step.\n2. Second step.")
    assert units[0] == "Connect on UDP port 51820."
    assert "First step." in units


@pytest.fixture(scope="module")
def engine():
    if not (ROOT / "index" / "manifest.json").exists():
        pytest.skip("run `python rag_pipeline.py ingest` first")
    return QAEngine(write_traces=False, backend="extractive")


def test_intern_gets_refusal_for_q3_revenue(engine):
    r = engine.answer("What was Q3 revenue?", "intern")
    assert r["answer"] == REFUSAL and r["citations"] == [] and r["grounded"] is False
    assert all(c["doc_id"] != "fin_q3_2026_results" for c in engine.last_trace["retrieval"]["chunks"])


def test_finance_manager_gets_cited_answer(engine):
    r = engine.answer("What was Q3 revenue?", "finance_manager")
    assert "48.2" in r["answer"] and r["citations"][0]["doc_id"] == "fin_q3_2026_results"
    assert r["trace_id"].startswith("tr_")


def test_trace_has_required_fields(engine):
    engine.answer("What is the daily meal limit when travelling?", "employee")
    t = engine.last_trace
    for key in ("question", "user_role", "access_filters", "retrieval", "prompt", "answer", "citations", "latency_ms", "trace_id"):
        assert key in t
    c = t["retrieval"]["chunks"][0]
    assert "semantic_score" in c and "keyword_score" in c


def test_llm_output_citation_handling(engine, monkeypatch):
    """Exercise the OpenRouter path with a stubbed model."""
    engine.backend = "openrouter"
    try:
        monkeypatch.setattr(engine, "_generate_llm",
                            lambda msgs: "Employees can claim up to $75 per day for meals [2]. Alcohol is fine.")
        r = engine.answer("What is the daily meal limit when travelling?", "employee")
        assert r["answer"] == "Employees can claim up to $75 per day for meals [1]."   # uncited sentence dropped, renumbered
        assert len(r["citations"]) == 1 and r["citations"][0]["ref"] == 1
        monkeypatch.setattr(engine, "_generate_llm", lambda msgs: REFUSAL)
        assert engine.answer("What is the daily meal limit when travelling?", "employee")["citations"] == []
        monkeypatch.setattr(engine, "_generate_llm", lambda msgs: "The limit is $75 [9].")   # invalid ref
        assert engine.answer("What is the daily meal limit when travelling?", "employee")["answer"] == REFUSAL
    finally:
        engine.backend = "extractive"


def test_all_roles_known():
    assert len(ROLES) == 8
