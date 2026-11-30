---
name: scientific-pdf-structure
description: >-
  把科研 PDF（双栏/多栏论文、带合并单元格的表、编号公式、扫描页）解析成可引用、可核验的
  结构化文档。产出按原版面阅读顺序排列的正文、章节树、表格（HTML/Markdown）、图与表题注、
  公式与特殊字符、参考文献，以及每块的页码 + 包围盒定位。当任务需要"读论文并回答问题、
  翻译、抽取实验参数、核对表格数值、定位原句出处"，或需要判断某段内容是否真的写在原文里
  时使用。不适用于纯文本摘要扩写；不做科学含义解读。
---

# Scientific PDF Structure

Read a paper the way it is laid out, not the way the text stream happens to come out.

This skill turns one PDF into a document model where **every block carries its own
provenance** (page, bounding box, section path, column, whether the text came from the
text layer or from OCR). Downstream steps — translation, QA, parameter extraction,
table comparison — quote from that model instead of from a flattened dump, so a claim
can always be traced back to a rectangle on a page.

## When to use it

- Read / summarise / translate a research PDF, especially two-column or multi-column layouts.
- Extract experimental parameters, hyper-parameters, ablations, or numbers that live in tables.
- Answer a question about a specific passage and cite where it is (page + section + block).
- Check whether something is *actually reported* in the paper versus implied by the abstract.
- Handle scanned or low-text-layer PDFs where naive extraction returns garbage or nothing.

Not for: rewriting content in your own words, scientific interpretation, or figures whose
meaning must be understood — figures and equations are recovered as **structure only**
(caption, position, inner labels, symbol sequence), not interpreted.

## The four properties this skill is built around

| Requirement | How it is met | Where to look in the output |
| --- | --- | --- |
| 提得全 (nothing dropped) | body, captions, footnotes and references are all emitted; running heads / page numbers are moved to `decorations` instead of being deleted; `quality.text_coverage` reports kept/original characters | `document.json.quality`, `decorations` |
| 排得对 (order follows the page) | columns found from vertical gutters, page cut into full-width bands, each band ordered by (column, y, x); a table or figure spanning the gutter ends its band instead of swallowing a paragraph | `blocks[].column`, `blocks[].band`, `document.md` |
| 拆得清 (structure survives) | section tree with level + number, table grids with rowspan/colspan and multi-row headers, equations grouped from stacked rows | `sections`, `tables[]`, `equations[]` |
| 核得回 (traceable) | every block has `page`, `bbox`, `id`, `section`; Markdown lines carry `[p4 b012 §3.2]` anchors; `evidence.jsonl` is one locator per block | `evidence.jsonl`, `anchor` field |

Anything that cannot be read is reported, never filled in: `status`, `quality.warnings`,
`quality.glyph_issues`, and per-page `source: "text" | "ocr" | "none"` make the gaps visible.

## Workflow

1. **Identify the input.** Find the PDF (case.json path, or the only `*.pdf` beside it) and
   look at page count, whether a text layer exists, and the number of columns. `run_case.py`
   does this automatically; if you drive `pdfstruct.py` yourself, run it once with
   `--max-pages 2` first and read `document.json.quality` before committing to the full run.
2. **Run the parser.**
   ```
   python3 tools/run_case.py --case /input/case.json --task /input/task.md --out /app/output
   ```
   It writes `result.json` (contract fields mirrored + a superset), one `document.json` /
   `document.md` / `chunks.jsonl` / `evidence.jsonl` / `tables/` per PDF, and never throws on
   a malformed case file.
3. **Check the gates before answering.** `quality` must show `text_coverage` in 0.92–1.06,
   `reading_order_violations` ≤ 2, `glyph_loss_pct` ≤ 2, and a non-empty `sections` plus
   `title`. If a gate fails, say so in the answer and name the pages involved.
4. **Answer with anchors.** Every claim that comes from the paper carries its locator, e.g.
   *"the base width is 64 (p4 b021 §3.2)"*. Use `[p N b ID §sec]` exactly as emitted; do not
   invent page numbers, and do not cite a figure caption as if it were body text.
5. **Separate reported from unreported.** Before writing "the paper does not report X",
   grep the model (`chunks.jsonl`, `document.md`) for the term and its synonyms, then state
   one of: reported (with anchor) / absent from the readable text (with pages checked) /
   unreadable (OCR missing or glyph failure, with page).

## Commands

```bash
# whole document, text layer + OCR fallback
python3 tools/pdfstruct.py paper.pdf --out out/paper --ocr auto

# first pages only, when you need a quick look at layout
python3 tools/pdfstruct.py paper.pdf --out out/head --max-pages 3

# force OCR (scanned file with no text layer), 300 dpi by default
python3 tools/pdfstruct.py scan.pdf --out out/scan --ocr force --dpi 300

# self-check only: coverage, order violations, structure counts, gates
python3 tools/selfcheck.py paper.pdf
```

`--ocr auto` tries the text layer first and only falls back to OCR on pages whose glyph
payload is implausibly small. It tries pytesseract, then the `tesseract` CLI (TSV), then an
external `ocr-tool`; if none is installed it reports `ocr.available=false` with the reason
and marks those pages `source: "none"` rather than emitting empty text.

## Output contract handling

`case.json` may declare `output_contract` (a list of field names, or a dict). `run_case.py`
mirrors every declared field into `result.json` by name (`markdown`, `sections`, `tables`,
`figures`, `equations`, `references`, `page_count`, `chunks`, `quality`, `evidence`,
`title`, `authors`), and adds a superset under `documents`, `markdown`, `document_json`,
`quality`, `artifacts`. A field the model does not produce is set to `null` and listed in
`notes` — the contract is never satisfied by fabricating a placeholder string.

## Known limits (state them, do not hide them)

- **Equations.** A display formula typeset as stacked rows is emitted as one element with
  its rows kept in `lines`, but the linear text is the glyph sequence in reading order, so
  fractions and large operators come out linear (`1 −βt xt−1, βtI`) rather than as LaTeX.
  Superscripts are marked only when the PDF flags them or the glyphs are ≥30 % smaller and
  raised; a formula set entirely in small optical sizes keeps its raw glyphs on purpose.
- **Subscripts.** PyMuPDF exposes no subscript flag; subscripts are inferred from size and
  baseline shift, and long runs are left as plain text instead of being wrapped in `_{…}`.
- **Tables.** `find_tables()` handles rules, merged cells and multi-page continuations with a
  column-count check; a borderless table laid out with whitespace only will be reported as
  text and flagged in `quality.warnings` rather than guessed into a grid.
- **Complex typography.** Vertical text, rotated marginal stamps and hand annotations are
  moved to `decorations` or `annotations`; they are not merged into the body.
- **Two-column figures spanning the gutter** end their band, so body text before and after
  the figure stays contiguous — but a paragraph that continues past a full-width float is
  split at the float and marked `continues: true`.

See `reference/reading-order.md`, `reference/tables.md`, `reference/evidence.md` for the
rules in detail, and `examples/` for the exact shape of a call and its output.
