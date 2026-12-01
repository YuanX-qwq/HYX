#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Layout-aware PDF text extractor for the document-parsing skill.

Usage:
  python pdf_parse_helper.py INPUT.pdf [--out OUT.json] [--dpi 150] [--force-ocr]

Tries, in order:
  1. PyMuPDF (fitz)  -> text + block coordinates + column hint
  2. pdfplumber      -> text + tables
  3. pypdf           -> plain text fallback

When the text layer is empty (or --force-ocr), it renders pages and (if the
platform's ocr-tool is unavailable) reports that OCR must be handled externally,
rather than inventing text.

Output JSON keys: pages[], blocks[], tables[], has_text_layer, needs_ocr.
Each block: {page, x0, y0, x1, y1, text, size, font, column}.
"""
import json
import sys
import os


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return
    pdf = args[0]
    out = None
    force_ocr = False
    dpi = 150
    i = 1
    while i < len(args):
        if args[i] == "--out" and i + 1 < len(args):
            out = args[i + 1]; i += 2
        elif args[i] == "--force-ocr":
            force_ocr = True; i += 1
        elif args[i] == "--dpi" and i + 1 < len(args):
            dpi = int(args[i + 1]); i += 2
        else:
            i += 1
    if not os.path.exists(pdf):
        print(json.dumps({"error": "file not found", "path": pdf}, ensure_ascii=False))
        sys.exit(1)

    result = {"pages": [], "blocks": [], "tables": [], "has_text_layer": False, "needs_ocr": False}

    # Attempt 1: PyMuPDF
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(pdf)
        total_chars = 0
        for pno, page in enumerate(doc):
            pw, ph = page.rect.width, page.rect.height
            page_info = {"page": pno + 1, "width": pw, "height": ph, "rotation": page.rotation}
            d = page.get_text("dict")
            for b in d.get("blocks", []):
                if b.get("type") != 0:
                    continue
                for line in b.get("lines", []):
                    spans = []
                    line_text = ""
                    for sp in line.get("spans", []):
                        t = sp.get("text", "")
                        line_text += t
                        spans.append({
                            "text": t,
                            "size": round(float(sp.get("size", 0)), 1),
                            "font": sp.get("font", ""),
                            "bbox": [round(v, 1) for v in sp.get("bbox", [0, 0, 0, 0])],
                        })
                    if line_text.strip():
                        total_chars += len(line_text)
                        x0 = min(s["bbox"][0] for s in spans); y0 = min(s["bbox"][1] for s in spans)
                        x1 = max(s["bbox"][2] for s in spans); y1 = max(s["bbox"][3] for s in spans)
                        # column hint: left half vs right half of the page
                        column = "left" if (x0 + x1) / 2 < pw * 0.5 else "right"
                        result["blocks"].append({
                            "page": pno + 1, "x0": x0, "y0": y0, "x1": x1, "y1": y1,
                            "text": line_text, "size": spans[0]["size"] if spans else 0,
                            "font": spans[0]["font"] if spans else "", "column": column,
                            "spans": spans,
                        })
            result["pages"].append(page_info)
        result["has_text_layer"] = total_chars > 50
        if result["has_text_layer"] and not force_ocr:
            _emit(result, out)
            return
    except ImportError:
        pass
    except Exception as e:
        result["pymupdf_error"] = str(e)

    # Attempt 2: pdfplumber (tables + text)
    try:
        import pdfplumber
        with pdfplumber.open(pdf) as pdf_:
            for pno, page in enumerate(pdf_.pages):
                for t in page.extract_tables() or []:
                    result["tables"].append({"page": pno + 1, "rows": t})
                txt = page.extract_text() or ""
                if txt.strip() and not result["has_text_layer"]:
                    result["has_text_layer"] = True
        if result["has_text_layer"] and not force_ocr:
            _emit(result, out)
            return
    except ImportError:
        pass
    except Exception as e:
        result["pdfplumber_error"] = str(e)

    # Attempt 3: pypdf (plain text only)
    try:
        from pypdf import PdfReader
        r = PdfReader(pdf)
        for pno, page in enumerate(r.pages):
            t = page.extract_text() or ""
            if t.strip() and not result["has_text_layer"]:
                result["has_text_layer"] = True
                result["pages"].append({"page": pno + 1, "text": t})
        if result["has_text_layer"] and not force_ocr:
            _emit(result, out)
            return
    except ImportError:
        pass
    except Exception as e:
        result["pypdf_error"] = str(e)

    result["needs_ocr"] = True
    result["note"] = "no usable text layer; render pages and run OCR (pdf-render-tool + ocr-tool)"
    _emit(result, out)


def _emit(result, out):
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
    print(text)


if __name__ == "__main__":
    main()
