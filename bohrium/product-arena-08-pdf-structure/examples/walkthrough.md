# Example: one call, and what comes back

## The call

```bash
mkdir -p /app/work/example && cp /input/paper.pdf /app/work/example/
python3 tools/run_case.py --case examples/case.json --out /app/work/example/out
```

`run_case.py` resolves the PDF from the case (an explicit path, or the only `*.pdf`
beside `case.json`), parses it, writes the model, then builds `result.json` by mirroring
every field named in `output_contract`.

## `result.json` (shape, trimmed)

```json
{
  "case_id": "case-1",
  "status": "ok",
  "page_count": 3,
  "sections": [
    {"id": "s1", "level": 1, "number": null, "title": "Abstract", "page": 1, "parent": null},
    {"id": "s2", "level": 1, "number": "1", "title": "1  Introduction", "page": 1, "parent": null},
    {"id": "s3", "level": 1, "number": "2", "title": "2  Method", "page": 3, "parent": null},
    {"id": "s4", "level": 1, "number": null, "title": "References", "page": 3, "parent": null}
  ],
  "tables": [
    {"id": "t01", "page": 2, "row_count": 4, "col_count": 4,
     "caption": "Table 1: Small models compared.",
     "markdown": "| Model |  | Top-1 | Top-5 |\n| --- | --- | ... |",
     "continued": false}
  ],
  "references": [
    {"n": 1, "text": "He, K. et al. Deep residual learning for image recognition. CVPR 2016.", "page": 3},
    {"n": 2, "text": "Vaswani, A. et al. Attention is all you need. NeurIPS 2017.", "page": 3}
  ],
  "evidence": [
    {"block_id": "p01.b005", "page": 1, "bbox": [56.0, 148.4, 544.0, 226.1], "section": "s1"}
  ],
  "quality": {"text_coverage": 1.023, "glyph_issue_count": 0, "warnings": [],
              "ocr_pages": [], "text_layer_pages": [1, 2, 3]},
  "notes": ["unreported or unreadable regions are listed in quality.unreadable and "
            "quality.warnings, none are guessed"]
}
```

## `document.md` (excerpt)

```markdown
# A Synthetic Probe for Two-Column PDF Extraction

*Layout Probe Group  <probe@example.org>*  [p1 b002 -]

<!-- page 1 -->

Abstract  [p1 b003 §Abstract]

We describe a synthetic two-column document ...  [p1 b004 §Abstract]

1  Introduction  [p1 b005 §1  Introduction]

Two-column text is the common case ... column by column.  [p1 b006 §1  Introduction]
```

## Answering a question with this output

> **Q:** What top-1 accuracy does the paper report for "Ours"?
> **A:** 78.4, in Table 1 (p2, table `t01`, row 4). The grid is rebuilt from cell
> rectangles, so the value is read from its own cell — not matched by proximity in a
> text dump.

> **Q:** Does the paper report an ablation on learning rate?
> **A:** No. `chunks.jsonl` and `document.md` were searched for "ablation", "learning
> rate" and "lr"; the only occurrence is Table 1's caption, which is a caption, not a
> result. Pages searched: 1–3, all with a text layer (`quality.text_layer_pages`).

Both answers carry a locator, and the second one names what was searched before saying
"no" — which is the difference between an evidence-backed absence and a guess.
