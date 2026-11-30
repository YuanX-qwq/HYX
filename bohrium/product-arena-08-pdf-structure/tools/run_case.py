#!/usr/bin/env python3
"""run_case.py -- run the parser inside the evaluation harness.

The harness hands a case as a JSON file plus a task.md, and expects a
result.json in the output directory. This script is the only glue between the
two, so a caller never has to guess where the PDF is or which field names the
case uses.

    python3 run_case.py --case /input/case.json --task /input/task.md \
        --out /app/output
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdfstruct  # noqa: E402


def find_pdfs(case_path: Path, case: dict) -> list[Path]:
    """Locate the input PDFs: explicit paths first, then a directory scan."""
    roots = [case_path.parent, Path("/input"), Path.cwd(), Path("/app/work")]
    found: list[Path] = []

    def add(p: Path) -> None:
        if p.suffix.lower() == ".pdf" and p.exists() and p.resolve() not in found:
            found.append(p.resolve())

    for value in walk_strings(case):
        add(Path(value).expanduser())
    for root in roots:
        if root.exists():
            for p in sorted(root.rglob("*.pdf")):
                add(p)
    return found


def walk_strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from walk_strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk_strings(v)


def pick_contract(case: dict) -> list[str]:
    for key in ("output_contract", "outputs", "expected_outputs", "result_fields", "fields"):
        value = case.get(key)
        if isinstance(value, list):
            return [str(v) for v in value]
        if isinstance(value, dict):
            return [str(k) for k in value]
    return []


def build_value(name: str, doc: dict, markdown: str, out_dir: Path):
    """Map a contract field name onto something we can actually support."""
    key = name.lower()
    if key in ("markdown", "md", "document_markdown", "text", "full_text", "content"):
        return markdown
    if key in ("json", "document_json", "structure", "document", "parsed"):
        return doc
    if key in ("sections", "outline", "toc", "headings"):
        return doc.get("sections", [])
    if key in ("tables", "table"):
        return doc.get("tables", [])
    if key in ("figures", "images"):
        return doc.get("figures", [])
    if key in ("equations", "formulas"):
        return doc.get("equations", [])
    if key in ("references", "bibliography", "citations"):
        return doc.get("references", [])
    if key in ("pages", "page_count"):
        return doc.get("page_count")
    if key in ("chunks", "segments"):
        return doc.get("chunks", [])
    if key in ("quality", "report", "metrics", "selfcheck"):
        return doc.get("quality", {})
    if key in ("evidence", "locators", "anchors"):
        return [{"block_id": b.get("id"), "page": b.get("page"),
                "bbox": b.get("bbox"), "section": b.get("section")}
                for b in doc.get("blocks", [])]
    if key in ("title",):
        return doc.get("title")
    if key in ("authors",):
        return doc.get("authors")
    # A field we do not model yet is reported as absent instead of invented.
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--task", default=None)
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--ocr", default="auto", choices=["auto", "off", "force"])
    ap.add_argument("--max-pages", type=int, default=None)
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    case_path = Path(args.case)
    case: dict = {}
    if case_path.exists():
        try:
            case = json.loads(case_path.read_text(encoding="utf-8"))
        except Exception as exc:  # a broken case file must not crash the run
            case = {}
            print("case.json unreadable: %r" % (exc,), file=sys.stderr)

    case_id = str(case.get("case_id") or case.get("id") or case_path.stem or "unknown")
    result: dict = {"case_id": case_id, "status": "ok", "notes": []}
    contract = pick_contract(case)

    pdfs = find_pdfs(case_path, case)
    if not pdfs:
        result["status"] = "failed"
        result["notes"].append("no PDF input found next to case.json")
        (out_dir / "result.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return 2

    docs = []
    for pdf in pdfs:
        try:
            doc = pdfstruct.parse_pdf(str(pdf), ocr=args.ocr, max_pages=args.max_pages)
            pdfstruct.write_outputs(doc, out_dir / pdf.stem)
            docs.append(doc)
        except Exception as exc:
            result["notes"].append("%s: %s" % (pdf.name, exc))

    if not docs:
        result["status"] = "failed"
        (out_dir / "result.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return 3

    primary = docs[0]
    md_path = out_dir / Path(primary["file"]).stem / "document.md"
    markdown = md_path.read_text(encoding="utf-8") if md_path.exists() else ""

    for field_name in contract:
        result[field_name] = build_value(field_name, primary, markdown, out_dir)

    # Superset so a downstream reader never depends on the contract names.
    result.update({
        "documents": [{"file": d["file"], "pages": d["page_count"],
                       "status": d["status"], "title": d.get("title")} for d in docs],
        "markdown": markdown,
        "document_json": primary,
        "quality": primary.get("quality", {}),
        "artifacts": {"document_md": str(md_path),
                      "document_json": str(md_path.with_name("document.json")),
                      "chunks": str(md_path.with_name("chunks.jsonl")),
                      "evidence": str(md_path.with_name("evidence.jsonl"))},
    })
    if not contract:
        result["notes"].append("case.json declared no output_contract; superset returned")
    result["notes"].append("unreported or unreadable regions are listed in "
                           "quality.unreadable and quality.warnings, none are guessed")

    (out_dir / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print("wrote %s" % (out_dir / "result.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
