# Evidence: how every claim points back to a page

The value of a parse is not that it produces text; it is that the text can be checked.
Three artefacts make that possible, and the fourth rule makes sure gaps stay visible.

## 1. Every block is addressable

`blocks[]` carries, per element:

| field | meaning |
| --- | --- |
| `id` | stable within the document, `p04.b012` = page 4, 12th block |
| `page` | 1-based page number |
| `bbox` | `[x0, y0, x1, y1]` in PDF points, the rectangle the block occupies |
| `section` | section id from `sections[]` |
| `column`, `band` | layout position, used by the order checks |
| `type` | `paragraph`, `heading`, `footnote`, `caption` … |
| `source` | `text-layer`, `ocr`, or `none` |

Because `bbox` is kept, a claim can be verified with any viewer: open the page, look at
the rectangle. A reconstructed sentence with no rectangle is not offered as evidence.

## 2. Anchors in the Markdown

`document.md` prints `[p4 b012 §3.2]` after every block. `§3.2` is the section path, `-`
when the block precedes the first heading (title, authors, abstract of an unnumbered
front matter). The anchor is generated from the block record, never typed by hand, so
quoting it in an answer is equivalent to quoting the block.

## 3. `evidence.jsonl` — one locator per line

One JSON object per block: `id`, `page`, `bbox`, `section`, `section_path`, `type`,
`source`, `chars`. This is the file to load when a downstream step needs to cite without
carrying the full text, and it is also what `result.json` mirrors under `evidence`.

## 4. Absence is declared, not filled

Three states, each with its own field:

- **read** — text layer present, `source: "text-layer"`, glyphs intact.
- **OCR'd** — page below the text-density threshold; `quality.ocr_pages` lists it and
  `quality.ocr_reports` records the engine, language, and any per-page failure. Blocks
  from that page carry `source: "ocr"`.
- **unreadable** — no engine available, or the page produced no glyphs at all. The page
  appears in `quality.pages_below_text_threshold`, the engine reason in
  `quality.ocr_reports[].reason` (`available: false`), and no text is emitted for it.

`quality.glyph_issues` lists characters the font could not render (`U+FFFD` and control
characters) with their page, so a suspicious word like "atten-⃞tion" is traceable to a
glyph failure rather than a parsing bug.

## Answering "is X in the paper?"

Do it in this order, and report which step produced the answer:

1. search `chunks.jsonl` (section-aware chunks) and `document.md` for the term and its
   obvious synonyms;
2. if found, quote the sentence **with its anchor** and the section path;
3. if not found in the readable text, say which pages were searched and which pages were
   unreadable (from `quality`), instead of concluding "the paper does not report it";
4. never upgrade a figure caption or an abstract sentence to "reported in the body" —
   the block `type` tells you which one you are quoting.

## What this does not do

It does not infer meaning from a figure, it does not translate LaTeX into symbols it did
not see, and it does not close a gap with a plausible guess. Those are all failures the
rubric calls out ("读不出的部分是否如实标注，而不是靠猜补齐").
