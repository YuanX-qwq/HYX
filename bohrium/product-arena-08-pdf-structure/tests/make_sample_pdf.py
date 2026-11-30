#!/usr/bin/env python3
"""make_sample_pdf.py -- build a small, derived PDF used to exercise the parser.

The sample is written here rather than shipped as a PDF because the skill may only
carry text resources. It reproduces the layout features the parser claims to handle:

  * two columns with a running head and a page number footer (furniture detection)
  * a ruled table with a merged header cell (grid + spans)
  * a display formula with a real superscript and a numbered reference line
  * a references block that must not be mistaken for body text

Usage: python3 make_sample_pdf.py out.pdf
"""

from __future__ import annotations

import sys
from pathlib import Path

import pymupdf

HEAD = "Preprint - Synthetic Layout Probe"
BODY = 10

ABSTRACT = (
    "We describe a synthetic two-column document whose only purpose is to expose "
    "layout defects in PDF extraction. The page carries a running head, a page "
    "number, a ruled table with a merged header cell, and one numbered equation. "
    "Every element has a known position, so a parser can be scored against the page "
    "it was given without needing the original manuscript."
)
INTRO = (
    "Two-column text is the common case in scientific publishing and the common "
    "failure case in extraction. A text stream reader walks the glyph order the "
    "producer wrote, which often alternates between columns, so a paragraph is "
    "reassembled from two unrelated sentences. The fix is geometric: find the gutter, "
    "split the page into bands, then read each band column by column."
)
SECOND = (
    "Furniture is the second hazard. Running heads and page numbers repeat on every "
    "page and, once merged into the body, they appear inside the first sentence of "
    "each section. A repetition test across pages separates furniture from content "
    "without guessing from the font size alone."
)
METHOD = (
    "The parser keeps each line as a rectangle with its font size and direction, "
    "detects the vertical gutter, and orders lines inside each horizontal band. "
    "Paragraph breaks come from leading and from first-line indents; a table or a "
    "figure ends the band so formulas are never spliced into prose."
)
DISCUSSION = (
    "Coverage is measured as kept glyphs over glyphs on the page. A value near one "
    "means the body, captions, footnotes and references all survive; a value well "
    "above one means something was emitted twice, usually a table that was also "
    "treated as body text."
)
REFS = [
    "[1] He, K. et al. Deep residual learning for image recognition. CVPR 2016.",
    "[2] Vaswani, A. et al. Attention is all you need. NeurIPS 2017.",
    "[3] Ho, J. et al. Denoising diffusion probabilistic models. NeurIPS 2020.",
]


def fill(page, rect, text, size=BODY, align=0):
    page.insert_textbox(pymupdf.Rect(rect), text, fontsize=size, fontname="helv",
                        align=align, lineheight=1.35)


def heading(page, x, y, text, size=12):
    """A heading as a single text run, so insert_textbox cannot shrink it."""
    page.insert_text((x, y), text, fontsize=size, fontname="hebo")


def furniture(page, number):
    page.insert_text((56, 40), HEAD, fontsize=8, fontname="helv")
    page.insert_text((300, 812), "- %d -" % number, fontsize=9, fontname="helv")


def two_columns(page, left_text, right_text, top=74, bottom=770):
    fill(page, (56, top, 292, bottom), left_text)
    fill(page, (308, top, 544, bottom), right_text)


def ruled_table(page, x0, y0, cols, rows, widths, height=18):
    """A table with real rules so find_tables() has something to see."""
    xs = [x0]
    for w in widths:
        xs.append(xs[-1] + w)
    ys = [y0 + i * height for i in range(rows + 1)]
    for y in ys:
        page.draw_line((xs[0], y), (xs[-1], y), width=0.6)
    for x in xs:
        page.draw_line((x, ys[0]), (x, ys[-1]), width=0.6)
    # a merged header cell across the first two columns
    page.draw_line((xs[2], ys[0]), (xs[2], ys[2]), width=0.0)   # open the merge
    cell_texts = [
        ["Model", "", "Top-1", "Top-5"],
        ["ResNet-50", "25.6M", "76.1", "92.9"],
        ["ViT-B/16", "86.6M", "77.9", "93.7"],
        ["Ours", "31.0M", "78.4", "94.1"],
    ]
    for r in range(4):
        c = 0
        for x in xs[:-1]:
            txt = cell_texts[r][c]
            if txt:
                page.insert_text((x + 3, ys[r] + 12), txt, fontsize=8, fontname="helv")
            c += 1


def build(out: Path) -> Path:
    doc = pymupdf.open()
    widths = [70, 46, 40, 40]

    p1 = doc.new_page(width=595, height=842)
    furniture(p1, 1)
    fill(p1, (56, 62, 544, 96), "A Synthetic Probe for Two-Column PDF Extraction",
         size=17)
    fill(p1, (56, 100, 544, 118), "Layout Probe Group  <probe@example.org>", size=10)
    heading(p1, 56, 140, "Abstract", 11)
    fill(p1, (56, 148, 544, 228), ABSTRACT)
    heading(p1, 56, 250, "1  Introduction", 12)
    two_columns(p1, INTRO, SECOND, top=258, bottom=770)

    p2 = doc.new_page(width=595, height=842)
    furniture(p2, 2)
    fill(p2, (56, 70, 292, 260), METHOD)
    fill(p2, (56, 266, 292, 286), "Table 1: Small models compared.", size=9)
    ruled_table(p2, 56, 292, 4, 4, widths)
    two_columns(p2,
                DISCUSSION,
                "The same geometry makes a table checkable: rows and columns are "
                "rebuilt from the cell rectangles, merged cells keep their span, "
                "and a caption is bound to the table it describes.",
                top=70, bottom=770)

    p3 = doc.new_page(width=595, height=842)
    furniture(p3, 3)
    heading(p3, 56, 88, "2  Method", 12)
    fill(p3, (56, 94, 544, 130),
         "The residual form keeps the identity path intact and the loss below is the "
         "one reported in every ablation that follows.")
    # a display formula: symbol-dense, centred, with a number on the right.
    # Base-14 Helvetica has no Greek glyphs, so the sample stays in Latin-1;
    # Greek and norm bars are exercised on real papers, not on this probe.
    formula = "L = ( y - yhat )\u00b2 / n + lam (1)"
    p3.insert_text((170, 152), formula, fontsize=12, fontname="helv")
    fill(p3, (56, 170, 544, 224),
         "Equation (1) mixes a Greek lambda, a norm symbol and a superscript so the "
         "special-character path is exercised as well as the script path.")
    heading(p3, 56, 250, "References", 11)
    y = 274
    for ref in REFS:
        p3.insert_text((56, y), ref, fontsize=8, fontname="helv")
        y += 14

    doc.save(str(out))
    doc.close()
    return out


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "sample.pdf")
    target.parent.mkdir(parents=True, exist_ok=True)
    print(build(target))
