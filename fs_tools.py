"""File system tools (Milestone 1), extended for the RAG milestone.

Milestone 1 exposed list_files / read_file / search_in_files to an LLM agent.
The same functions are reused here by the ingestion pipeline. `load_document`
is new: instead of flattening a file to plain text it returns ordered
*structural blocks* (headings with levels, paragraphs, tables), which is what
structure-aware chunking needs.

Block format: {"type": "heading" | "para" | "table", "level": int, "text": str}
Tables are returned as Markdown tables so they survive as one unit.
"""
from __future__ import annotations

import re
from pathlib import Path

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".md", ".txt"}


# --------------------------------------------------------------------------- Milestone 1 tools
def list_files(directory: str, extensions: set[str] | None = None) -> list[str]:
    """List supported files in a directory (recursive), sorted for determinism."""
    exts = extensions or SUPPORTED_EXTENSIONS
    root = Path(directory)
    if not root.is_dir():
        raise FileNotFoundError(f"Directory not found: {directory}")
    return sorted(str(p) for p in root.rglob("*") if p.is_file() and p.suffix.lower() in exts)


def read_file(path: str) -> str:
    """Return the plain text of a PDF, DOCX, MD or TXT file."""
    return "\n\n".join(b["text"] for b in load_document(path))


def search_in_files(directory: str, keyword: str) -> list[dict]:
    """Case-insensitive keyword search across files; returns matching lines."""
    hits = []
    for f in list_files(directory):
        for n, line in enumerate(read_file(f).splitlines(), 1):
            if keyword.lower() in line.lower():
                hits.append({"file": f, "line": n, "text": line.strip()})
    return hits


# --------------------------------------------------------------------------- structural loaders
def load_document(path: str) -> list[dict]:
    ext = Path(path).suffix.lower()
    if ext == ".md":
        return _blocks_from_markdown(Path(path).read_text(encoding="utf-8"))
    if ext == ".txt":
        return _blocks_from_text(Path(path).read_text(encoding="utf-8"))
    if ext == ".docx":
        return _blocks_from_docx(path)
    if ext == ".pdf":
        return _blocks_from_pdf(path)
    raise ValueError(f"Unsupported file type: {path}")


def rows_to_markdown(rows: list[list[str]]) -> str:
    rows = [[(c or "").strip().replace("\n", " ") for c in r] for r in rows if any(r)]
    if not rows:
        return ""
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * len(rows[0])]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(out)


def _blocks_from_markdown(md: str) -> list[dict]:
    blocks, lines, i = [], md.splitlines(), 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line.strip():
            i += 1
            continue
        m = re.match(r"^(#{1,6})\s+(.*)", line)
        if m:
            blocks.append({"type": "heading", "level": len(m.group(1)), "text": m.group(2).strip()})
            i += 1
            continue
        if line.lstrip().startswith("|"):
            tbl = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                tbl.append(lines[i].strip())
                i += 1
            blocks.append({"type": "table", "level": 0, "text": "\n".join(tbl)})
            continue
        para = []
        while i < len(lines) and lines[i].strip() and not re.match(r"^\s*(#{1,6}\s|\|)", lines[i]):
            para.append(lines[i].strip())
            i += 1
        blocks.append({"type": "para", "level": 0, "text": "\n".join(para)})
    return blocks


def _blocks_from_text(txt: str) -> list[dict]:
    """Plain text: supports setext headings (=== / ---), '#' headings and TSV tables."""
    lines = txt.splitlines()
    converted, i = [], 0
    while i < len(lines):
        line = lines[i]
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if line.strip() and re.fullmatch(r"=+", nxt.strip() or "x"):
            converted.append("# " + line.strip()); i += 2; continue
        if line.strip() and re.fullmatch(r"-+", nxt.strip() or "x"):
            converted.append("## " + line.strip()); i += 2; continue
        if "\t" in line:
            converted.append("| " + " | ".join(c.strip() for c in line.split("\t")) + " |")
            if i == 0 or "\t" not in lines[i - 1]:
                converted.append("|" + "---|" * len(line.split("\t")))
            i += 1; continue
        converted.append(line); i += 1
    return _blocks_from_markdown("\n".join(converted))


def _blocks_from_docx(path: str) -> list[dict]:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(path)
    blocks = []
    for child in doc.element.body.iterchildren():
        tag = child.tag.split("}")[-1]
        if tag == "p":
            p = Paragraph(child, doc)
            text = p.text.strip()
            if not text:
                continue
            style = (p.style.name or "") if p.style is not None else ""
            m = re.match(r"Heading (\d)", style)
            if m or style == "Title":
                blocks.append({"type": "heading", "level": int(m.group(1)) if m else 1, "text": text})
            elif style.startswith("List") and blocks and blocks[-1]["type"] == "para":
                blocks[-1]["text"] += "\n- " + text
            else:
                blocks.append({"type": "para", "level": 0, "text": ("- " + text) if style.startswith("List") else text})
        elif tag == "tbl":
            t = Table(child, doc)
            rows = [[c.text for c in r.cells] for r in t.rows]
            blocks.append({"type": "table", "level": 0, "text": rows_to_markdown(rows)})
    return blocks


def _blocks_from_pdf(path: str) -> list[dict]:
    """Use font size / weight to recover headings and pdfplumber to recover tables."""
    import pdfplumber

    blocks: list[dict] = []
    with pdfplumber.open(path) as pdf:
        pages_lines = []
        sizes = []
        for page in pdf.pages:
            tables = page.find_tables()
            bboxes = [t.bbox for t in tables]
            words = page.extract_words(extra_attrs=["size", "fontname"], keep_blank_chars=False)

            def in_table(w):
                return any(b[0] - 1 <= w["x0"] and w["x1"] <= b[2] + 1 and b[1] - 1 <= w["top"] and w["bottom"] <= b[3] + 1
                           for b in bboxes)

            items = []  # (top, kind, payload)
            line_map: dict[int, list] = {}
            for w in words:
                if in_table(w):
                    continue
                line_map.setdefault(round(w["top"]), []).append(w)
            for top, ws in line_map.items():
                ws.sort(key=lambda w: w["x0"])
                size = max(w["size"] for w in ws)
                bold = all("Bold" in w["fontname"] for w in ws)
                sizes.append(size)
                items.append((top, "line", {"text": " ".join(w["text"] for w in ws), "size": size, "bold": bold}))
            for t in tables:
                items.append((t.bbox[1], "table", rows_to_markdown(t.extract())))
            items.sort(key=lambda x: x[0])
            pages_lines.append(items)

        body_size = max(set(sizes), key=sizes.count) if sizes else 10
        heading_sizes = sorted({round(s, 1) for s in sizes if s > body_size + 0.5}, reverse=True)

        para: list[str] = []

        def flush():
            if para:
                blocks.append({"type": "para", "level": 0, "text": " ".join(para)})
                para.clear()

        for items in pages_lines:
            for _, kind, payload in items:
                if kind == "table":
                    flush()
                    if payload:
                        blocks.append({"type": "table", "level": 0, "text": payload})
                    continue
                if payload["bold"] and round(payload["size"], 1) in heading_sizes:
                    flush()
                    level = heading_sizes.index(round(payload["size"], 1)) + 1
                    blocks.append({"type": "heading", "level": level, "text": payload["text"]})
                else:
                    # a new paragraph starts after a heading or a table; lines of the
                    # same paragraph are joined
                    para.append(payload["text"])
            flush()
    return _split_pdf_paragraphs(blocks)


def _split_pdf_paragraphs(blocks):
    # pdfplumber merges consecutive paragraphs under one heading; that is fine
    # for chunking (they share a heading path), so keep as-is.
    return blocks
