#!/usr/bin/env python3
"""batch_check.py -- parse several PDFs and print one comparison row each.

    python3 batch_check.py out.csv paper1.pdf paper2.pdf ...

The columns are the numbers an editor asks about: coverage, ordering violations,
sentence splits, glyph loss, and how many sections / tables / figures / equations /
references were recovered. A CSV is written so the numbers can be quoted in a report
instead of being retyped.
"""

from __future__ import annotations

import csv
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdfstruct  # noqa: E402
import selfcheck  # noqa: E402

FIELDS = ["file", "pages", "text_coverage", "order_violations", "mid_sentence_splits",
          "glyph_loss_pct", "sections", "max_level", "tables", "figures", "equations",
          "references", "ocr_pages", "gates"]


def row(path: str) -> dict:
    doc = pdfstruct.parse_pdf(path)
    if doc.get("status") == "failed":
        return {"file": Path(path).name, "gates": doc.get("reason", "failed")}
    chk = selfcheck.run(path)
    st = chk["structure"]
    return {
        "file": Path(path).name,
        "pages": doc["page_count"],
        "text_coverage": doc["quality"]["text_coverage"],
        "order_violations": chk["reading_order_violations"],
        "mid_sentence_splits": chk["mid_sentence_splits"],
        "glyph_loss_pct": chk["glyph_loss_pct"],
        "sections": st["sections"],
        "max_level": st["max_level"],
        "tables": len(doc["tables"]),
        "figures": len(doc["figures"]),
        "equations": len(doc["equations"]),
        "references": len(doc["references"]),
        "ocr_pages": len(st["ocr_pages"]),
        "gates": "; ".join(selfcheck.gates(chk)) or "pass",
    }


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    out_csv, pdfs = argv[1], argv[2:]
    rows = [row(p) for p in pdfs]
    for r in rows:
        print(" | ".join("%s=%s" % (k, r.get(k)) for k in FIELDS if k in r))
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow(r)
    Path(out_csv).write_text(buf.getvalue(), encoding="utf-8")
    print("csv: %s" % out_csv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
