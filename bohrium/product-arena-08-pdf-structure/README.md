# scientific-pdf-structure

A skill that reads a research PDF as a **page layout**, not as a text stream, and hands
back a document model in which every block can be traced to a rectangle on a page.

Deliverable of Bohrium Playground challenge `product-arena-08-3027d350` —
"阅读01｜文献文档解析".

---

## What problem it solves

Three defects are common to every naive `pdfminer` / `pdftotext` pipeline, and each one
silently poisons the work that follows:

1. **Column bleed.** On a two-column paper the extracted stream alternates between
   columns, so a paragraph is rebuilt from two unrelated sentences.
2. **Furniture in the body.** Running heads and page numbers land inside the first line
   of every section.
3. **Structure flattening.** Tables become a wall of words, section levels disappear,
   formulas lose their sub/superscripts, and nothing carries a page number, so no claim
   can be checked against the source.

This skill rebuilds the order from geometry, keeps furniture aside without deleting it,
recovers grids and section levels, and attaches `page + bbox + section` to every element.

## Install

The skill is a directory of Python source and text. No package manager step:

```bash
mkdir -p /skills/weekly-skill
cp -r SKILL.md tools reference examples tests /skills/weekly-skill/
pip install pymupdf        # the only required dependency
```

`requirements.txt` and a `Dockerfile` (python:3.13-slim + pymupdf) are included for
environments that build a container instead; `skills/index.json` is a machine-readable
pointer to the skill id, its entrypoints and its resources.

`pytesseract` / `tesseract` / an external `ocr-tool` are optional; without them the
skill still parses text-layer PDFs and *reports* which pages it could not read.

## Use

Inside the evaluation harness (input `/input/case.json`, output `/app/output`):

```bash
python3 tools/run_case.py --case /input/case.json --task /input/task.md --out /app/output
```

Directly, on a paper:

```bash
python3 tools/pdfstruct.py paper.pdf --out out/paper       # document.json + .md + tables
python3 tools/selfcheck.py paper.pdf                      # coverage / order / structure
python3 tools/batch_check.py out/batch.csv a.pdf b.pdf    # one row per paper
```

## Outputs

| file | content |
| --- | --- |
| `document.json` | `title`, `authors`, `sections[]` (level, number, path, page, parent), `blocks[]` (id, page, bbox, column, band, section, type, source), `tables[]` (cells with `r0/r1/c0/c1`, spans, markdown, html, caption, `continued`), `figures[]` (caption, inner labels), `equations[]` (number, rows, normalized text), `references[]`, `decorations[]`, `chunks[]`, `quality{}` |
| `document.md` | reading-order Markdown; every block ends with `[p4 b012 §3.2]` |
| `chunks.jsonl` | section-aware chunks (≤1400 chars) for retrieval / translation |
| `evidence.jsonl` | one locator per block: id, page, bbox, section, type, source, chars |
| `tables/tNN.md`, `tables/tNN.html` | the same grid in a flat and a span-aware form |
| `result.json` | only when run through `run_case.py`: contract fields + superset + `case_id` |

## Validation on real papers

Numbers from `tools/batch_check.py`; all three are public arXiv PDFs used only as local
test material and are **not** shipped in this bundle (the skill may carry text only —
`tests/make_sample_pdf.py` regenerates an equivalent probe instead).

| paper | pages | coverage | order violations | mid-sentence splits | glyph loss | sections | tables | figures | equations | references |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ResNet (1512.03385), 2-col | 12 | 0.951 | 0 | 10 | 0.0 % | 16 | 14 | 8 | 2 | 59 |
| DDPM (2006.11239), 2-col, math-heavy | 25 | 0.954 | 0 | 19 | 0.0 % | 19 | 5 | 20 | 69 | 80 |
| Llama 2 (2307.09288), 2-col, appendix | 77 | 0.884 | 0 | 24 | 0.0 % | 22 | 43 | 34 | 7 | 13 |
| synthetic probe (3 pages) | 3 | 1.023 | 0 | 0 | 0.0 % | 4 | 1 | 0 | 1 | 3 |

"Order violations" counts only a column that goes backwards **inside one band**; a page
legitimately restarts at column 0 below a full-width table or figure, and the block
record carries `band` so that restart is not scored as a defect.

Reading these numbers honestly:

- **coverage < 1** means some glyphs never landed in an element — usually a table drawn
  without rules, whose text stays in the body but is not counted as grid content.
  1.023 on the probe is the reverse case: the table's text is counted both as body and as
  cell content.
- **Llama 2 at 0.884** is the weakest case: 77 pages with many full-width appendix tables.
- **mid-sentence splits** are not an error metric on their own: real papers break a
  sentence across a float, and a paragraph that continues after a full-width table is
  marked `continues: true` rather than glued to the table.
- **references are under-counted on Llama 2** (13 entries for a ~200-item bibliography):
  the block is emitted in full as text, but entry splitting stops where the numbering
  pattern changes. This is a known, documented gap, not a silent one.

## Failure handling

| situation | behaviour |
| --- | --- |
| encrypted / unreadable PDF | `status: "refused"` with the reason, no partial text |
| page with no usable text layer | OCR attempted (`auto`); pages marked `source: "ocr"` with engine + confidence |
| no OCR engine available | `quality.ocr_reports[].available=false` + reason, page marked `source: "none"`, nothing invented |
| borderless table | text kept in body, warning in `quality.warnings` |
| malformed `case.json` | `run_case.py` writes `status: "failed"` + reason + `case_id`, exit code ≠ 0 |
| field in `output_contract` the model does not produce | set to `null` and named in `notes` |

## Self-check gates

`tools/selfcheck.py` fails the run when any of: coverage outside 0.92–1.06, more than 2
band-internal reading-order violations, glyph loss above 2 %, missing title / sections /
tables, or fewer than 3 sections. `tools/batch_check.py` prints `gates=pass` when clean.

## Repository

`GITHUB_URL.txt` at the bundle root carries the public repository on its first line and
the entry file of this bundle (`SKILL.md`) on its second.

- Repository: <https://github.com/YuanX-qwq/HYX> (public, opens without a login)
- This bundle: <https://github.com/YuanX-qwq/HYX/tree/main/bohrium/product-arena-08-pdf-structure>
  — the same files as this directory, committed as is.
- Same-challenge sibling: `pdf-literature-parser/` — an independent implementation of
  `product-arena-08-3027d350`, kept for comparison. The code graded here is
  `tools/*.py` in this directory.

## Limits, stated on purpose

- Equations are recovered as **structure** (rows, number, page, symbol sequence), not
  converted to LaTeX: a stacked fraction comes out linear.
- Subscripts are inferred from size and baseline; long runs stay plain rather than being
  wrapped in invented `_{…}` markers.
- No scientific interpretation: figure meaning, symbol semantics and claim verification
  are out of scope. The skill delivers verifiable text, not conclusions.
