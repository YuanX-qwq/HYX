# Tables: grid, spans, captions, continuations

A table is the part of a paper that most often survives extraction as "a wall of words".
The goal here is a grid that keeps cell ownership, so an experimental value can be
compared with the number the paper prints.

## Detection

`tables.build_from_pymupdf()` uses PyMuPDF's `find_tables()` on each page, which relies
on ruling lines. Two filters cut the usual false positives:

- a "table" covering essentially the whole page frame (a page border or a boxed figure)
  is discarded,
- a table is only kept when it has at least two rows and two columns of non-empty cells.

A table drawn only with whitespace alignment (no rules) is **not** guessed into a grid.
Its text stays in the body and a warning is added to `quality.warnings`, so a reader
knows the grid is missing rather than wrong.

## The grid

Cell rectangles from `find_tables()` are expanded into a full row/column matrix: every
cell edge is projected to a shared set of x and y coordinates, and a cell that spans
several of them gets `rowspan` / `colspan`. That is what makes merged headers work:

| model | top-1 | top-5 |
| --- | --- | --- |
| A (merged over two columns) | 71.2 | 90.1 |

Rows are emitted in page order, cells in column order, so `t["cells"][r][c]` is the cell
at that grid position regardless of how many of its neighbours are merged.

Two serialisations are produced for each table:

- `to_html()` — span-aware, authoritative. Column and row merges are expressed as
  `rowspan`/`colspan`, so a reader that understands HTML sees the true shape.
- `to_markdown()` — flattened: a merged cell is repeated, and a comment
  `<!-- merged cells r1c2-r2c2 -->` records where the merge was. Markdown cannot express
  spans, so the comment is the honest alternative to silently duplicating content.

## Captions

`attach_captions()` assigns captured "Table N:" / "TABLE N" lines greedily, one caption
per table, choosing the nearest caption whose horizontal extent overlaps the table. Two
tables no longer receive the same caption. When the first row of `find_tables()` output
is actually a caption ("Table 3: Ablation …"), it is moved out of `cells` into
`caption` instead of becoming a header.

## Continuations

`merge_continuation()` joins a table that is cut by a page break when

- the following table starts at the top of the next page,
- the previous one ends near the bottom of its page,
- their column counts differ by at most one,
- the second one has no caption of its own.

The result keeps `pages: [4, 5]` and `continued: true`, so a reader can still see where
the break was. A continuation with a different column count is left separate rather
than force-fitted.

## Limitation worth stating

Nested tables inside a cell, tables rotated 90°, and tables whose rulings are drawn as
images (scanned pages) are outside this model. Scanned pages go through OCR first; if
the OCR engine is missing, the page is reported `source: "none"` and the table is not
invented.
