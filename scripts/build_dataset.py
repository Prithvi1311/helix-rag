"""Render dataset_source.DOCS into data/docs/ (md, docx, pdf, txt) and write
data/access_rules.json.

    python scripts/build_dataset.py
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset_source import DOCS  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "docs"


def parse_blocks(md):
    """Very small Markdown block parser: heading / table / list / paragraph."""
    blocks, lines, i = [], md.strip().splitlines(), 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line.strip():
            i += 1
            continue
        m = re.match(r"^(#{1,6})\s+(.*)", line)
        if m:
            blocks.append(("heading", len(m.group(1)), m.group(2)))
            i += 1
            continue
        if line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r"-+", c) for c in cells):
                    rows.append(cells)
                i += 1
            blocks.append(("table", rows))
            continue
        if re.match(r"^(\d+\.|-)\s+", line):
            items = []
            while i < len(lines) and re.match(r"^(\d+\.|-)\s+", lines[i]):
                items.append(re.sub(r"^(\d+\.|-)\s+", "", lines[i]))
                i += 1
            blocks.append(("list", items))
            continue
        para = []
        while i < len(lines) and lines[i].strip() and not re.match(r"^(#|\||\d+\.\s|-\s)", lines[i]):
            para.append(lines[i].strip())
            i += 1
        blocks.append(("para", " ".join(para)))
    return blocks


def write_md(doc, path):
    path.write_text(doc["body"].strip() + "\n", encoding="utf-8")


def write_txt(doc, path):
    out = []
    for b in parse_blocks(doc["body"]):
        if b[0] == "heading":
            out += [b[2], ("=" if b[1] == 1 else "-") * len(b[2]), ""]
        elif b[0] == "table":
            out += ["\t".join(r) for r in b[1]] + [""]
        elif b[0] == "list":
            out += [f"{n}. {t}" for n, t in enumerate(b[1], 1)] + [""]
        else:
            out += [b[1], ""]
    path.write_text("\n".join(out).strip() + "\n", encoding="utf-8")


def write_docx(doc, path):
    from docx import Document
    d = Document()
    d.core_properties.title = doc["title"]
    for b in parse_blocks(doc["body"]):
        if b[0] == "heading":
            d.add_heading(b[2], level=b[1])
        elif b[0] == "table":
            rows = b[1]
            t = d.add_table(rows=len(rows), cols=len(rows[0]))
            t.style = "Table Grid"
            for r, row in enumerate(rows):
                for c, val in enumerate(row):
                    t.cell(r, c).text = val
        elif b[0] == "list":
            for it in b[1]:
                d.add_paragraph(it, style="List Number")
        else:
            d.add_paragraph(b[1])
    d.save(path)


def write_pdf(doc, path):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    ss = getSampleStyleSheet()
    story = []
    for b in parse_blocks(doc["body"]):
        if b[0] == "heading":
            story.append(Paragraph(b[2], ss[f"Heading{min(b[1], 3)}"]))
        elif b[0] == "table":
            t = Table(b[1])
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                                   ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")]))
            story += [t, Spacer(1, 8)]
        elif b[0] == "list":
            for n, it in enumerate(b[1], 1):
                story.append(Paragraph(f"{n}. {it}", ss["BodyText"]))
        else:
            story.append(Paragraph(b[1], ss["BodyText"]))
    SimpleDocTemplate(str(path), pagesize=A4, title=doc["title"]).build(story)


WRITERS = {"md": write_md, "txt": write_txt, "docx": write_docx, "pdf": write_pdf}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for f in OUT.iterdir():
        f.unlink()
    rules = {}
    for doc in DOCS:
        fname = f"{doc['doc_id']}.{doc['fmt']}"
        WRITERS[doc["fmt"]](doc, OUT / fname)
        if doc["allowed_roles"] is not None:          # undeclared docs get no rule
            rules[fname] = {
                "doc_id": doc["doc_id"], "title": doc["title"],
                "department": doc["department"], "sensitivity": doc["sensitivity"],
                "allowed_roles": doc["allowed_roles"], "last_updated": doc["last_updated"],
            }
    (ROOT / "data" / "access_rules.json").write_text(json.dumps(rules, indent=2) + "\n")
    print(f"Wrote {len(DOCS)} documents and {len(rules)} access rules to {OUT}")


if __name__ == "__main__":
    main()
