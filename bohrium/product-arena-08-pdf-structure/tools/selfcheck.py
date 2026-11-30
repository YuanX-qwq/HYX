#!/usr/bin/env python3
"""selfcheck.py -- measurable quality checks for the parser.

Runs the parser on a PDF and reports objective numbers instead of an opinion:

    python3 selfcheck.py paper.pdf [--ocr auto] [--json out.json]

Metrics
    text_coverage       characters kept in blocks/tables/captions/equations
                        divided by characters in the raw text layer. A low
                        number means text was dropped; a number above 1.0
                        means text was duplicated.
    reading_order_viol  consecutive blocks on one page that move backwards
                        into an earlier column while moving down the page --
                        the signature of cross-column interleaving.
    mid_sentence_splits paragraphs that end without terminal punctuation and
                        whose successor starts lowercase (a sign the reading
                        order cut a sentence in two).
    hyphen_leftovers    blocks still ending in a hard hyphen.
    structure           which structural elements were found.
    glyph_loss_pct      share of characters that cannot be decoded.

Exit code is 0 when the heuristic gates pass, 1 otherwise, so the script can
be used as a regression test in CI.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pdfstruct


def strip_ws(text):
    return re.sub(r"\s+", "", text or "")


def run(path, ocr="auto", max_pages=None):
    model = pdfstruct.parse_pdf(path, out_dir=None, ocr=ocr, max_pages=max_pages)
    if model.get("status") not in ("success", "partial"):
        return {"file": path, "status": model.get("status"), "reason": model.get("reason")}

    blocks = model["blocks"]
    kept = sum(len(strip_ws(b["text"])) for b in blocks)
    kept += sum(len(strip_ws(" ".join(str(c["text"]) for r in t["rows"] for c in r)))
                for t in model["tables"])
    kept += sum(len(strip_ws(f.get("caption") or "")) for f in model["figures"])
    kept += sum(len(strip_ws(f.get("inner_text") or "")) for f in model["figures"])
    kept += sum(len(strip_ws(t.get("unassigned_text") or "")) for t in model["tables"])
    kept += sum(len(strip_ws(e["text"])) for e in model["equations"])
    raw = sum(model["quality"]["chars_per_page"])
    raw_non_ws = None
    coverage = (kept / raw) if raw else 0.0

    violations = []
    prev = None
    for b in blocks:
        # A page cut into bands legitimately restarts at column 0 below a
        # full-width float, and a bottom footnote sits outside the column flow.
        same_band = prev is not None and prev.get("band") == b.get("band")
        no_flow = b["type"] in ("footnote", "caption") or (
            prev and prev["type"] in ("footnote", "caption"))
        if prev and b["page"] == prev["page"] and b["type"] != "heading" and same_band \
                and not no_flow:
            if b["column"] is not None and prev["column"] is not None:
                if b["column"] < prev["column"] and b["bbox"][1] > prev["bbox"][1] + 4:
                    violations.append({"page": b["page"], "from": prev["id"], "to": b["id"],
                                       "columns": [prev["column"], b["column"]]})
        prev = b

    splits = []
    for a, b in zip(blocks, blocks[1:]):
        ta, tb = a["text"].strip(), b["text"].strip()
        if a["type"] == "paragraph" and b["type"] == "paragraph" and ta and tb:
            if not re.search(r"[.!?。！？:：)\]\"'”’]$", ta) and tb[:1].islower():
                splits.append({"from": a["id"], "to": b["id"], "tail": ta[-40:]})

    hyphen = [b["id"] for b in blocks if b["text"].rstrip().endswith("-")]
    glyph_chars = sum(len(b["text"]) for b in blocks) or 1
    glyph_bad = sum(1 for b in blocks for ch in b["text"] if ch == "\ufffd")
    structure = {
        "title": bool(model.get("title")), "authors": bool(model.get("authors")),
        "abstract": any(re.match(r"^(abstract|摘要)", s["title"], re.I) for s in model["sections"]),
        "sections": len(model["sections"]),
        "max_level": max([s["level"] for s in model["sections"]] or [0]),
        "tables": len(model["tables"]),
        "figures": len(model["figures"]),
        "equations": len(model["equations"]),
        "numbered_equations": sum(1 for e in model["equations"] if e.get("number")),
        "references": len(model["references"]),
        "footnotes": sum(1 for b in blocks if b["type"] == "footnote"),
        "headers_footers_removed": len(model["decorations"]),
        "ocr_pages": model["quality"]["ocr_pages"],
    }
    result = {
        "file": path, "status": model["status"], "pages": model["page_count"],
        "body_font": model["body_font_size"],
        "text_coverage": round(coverage, 3),
        "chars_kept": kept, "chars_raw": raw,
        "reading_order_violations": len(violations), "violation_samples": violations[:5],
        "mid_sentence_splits": len(splits), "split_samples": splits[:5],
        "hyphen_leftovers": len(hyphen),
        "glyph_loss_pct": round(100.0 * glyph_bad / glyph_chars, 3),
        "structure": structure,
        "warnings": model["quality"]["warnings"],
    }
    return result


def gates(res):
    """Pass/fail thresholds used by the regression test."""
    problems = []
    if res.get("status") not in ("success", "partial"):
        return ["parse status %s" % res.get("status")]
    if res["text_coverage"] < 0.92:
        problems.append("coverage %.2f < 0.92" % res["text_coverage"])
    if res["text_coverage"] > 1.06:
        problems.append("coverage %.2f > 1.06 (duplicated text)" % res["text_coverage"])
    if res["reading_order_violations"] > 2:
        problems.append("%d reading-order violations" % res["reading_order_violations"])
    if res["glyph_loss_pct"] > 2.0:
        problems.append("glyph loss %.1f%%" % res["glyph_loss_pct"])
    st = res["structure"]
    for key in ("title", "sections", "tables"):
        if not st.get(key):
            problems.append("missing %s" % key)
    if st["sections"] < 3:
        problems.append("only %d sections" % st["sections"])
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--ocr", choices=["auto", "off", "force"], default="auto")
    ap.add_argument("--max-pages", type=int, default=None)
    ap.add_argument("--json", default=None)
    ap.add_argument("--no-gate", action="store_true")
    args = ap.parse_args()
    res = run(args.pdf, args.ocr, args.max_pages)
    problems = gates(res) if not args.no_gate else []
    res["gates"] = problems
    print(json.dumps(res, ensure_ascii=False, indent=1))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(res, fh, ensure_ascii=False, indent=1)
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
