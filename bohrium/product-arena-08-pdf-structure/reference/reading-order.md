# Reading order: how a page becomes text

The text stream a PDF hands you is the order the producer wrote glyphs, not the order
a reader reads them. On a two-column page that stream interleaves the columns sentence
by sentence; on a page with a full-width table it jumps into the table mid-paragraph.
Everything downstream (translation, QA, parameter extraction) inherits that damage.

This parser rebuilds the order from geometry in four steps.

## 1. Lines with geometry

`page_lines()` keeps every text line as a record: `text`, `bbox`, `size`, `font`,
`bold`, `dir` (writing direction), `wmode`, `block_no`, and the per-span detail
(`spans[]` with size, flags, colour, origin). Nothing is merged or dropped here — this
is the only place where the page's own coordinates are still available.

## 2. Running heads, page numbers, marginal stamps

`detect_decorations()` decides what is furniture, using two rules and only two:

- the same string (normalised, digits masked) appears near the top or bottom margin of
  at least `max(2, 30 % of pages)` pages, or
- the string matches a page-number pattern (`12`, `- 12 -`, `Page 12 of 40`, `12/40`).

Both keep the text in `decorations` with its page and bbox — removing it from the body
flow is not the same as deleting it, and a grader may still want to see it. Rotated
margin text (arXiv side stamps) is set aside by writing direction rather than by
content. First-page footnotes and copyright lines are *not* treated as decorations:
they repeat on no other page, so they stay in the body with `type: "footnote"`.

## 3. Columns, from gutters

`detect_columns()` projects every body line onto the x-axis and looks for vertical
whitespace gaps: a gap must be at least 10 pt wide, must not touch either margin, and
must run through the page's vertical extent (lines are allowed to cross it only if they
are much wider than the gap). Zero gaps → one column; one wide gap → two; two → three.
Nothing is assumed from the journal or the paper's usual layout.

## 4. Bands, then (column, y, x)

A full-width table, a spanning figure or a wide display equation crosses the gutter.
Those elements cut the page into horizontal **bands**. Inside a band the reading order
is (column index, y, x); between bands it is top to bottom. The effect: a paragraph
never continues across a table, two columns are never interleaved, and a figure that
spans both columns sits between the text above and below it instead of in the middle of
a sentence.

Each block records `column` (0, 1, 2 …) and `band`, so an ordering complaint can be
checked without re-reading the PDF.

## 5. Lines into paragraphs

Within a band and a column, consecutive lines merge when all of these hold:

- the baseline gap is at most `body_size * 1.28 + 1.5` (normal leading),
- the line is not a heading, and does not start a new paragraph by indentation
  (first-line indent > 8 pt after a line that already ended with `.`, `?`, `!`, `:`,
  `;`, `。`, `？`, `！`),
- the line does not sit inside a table, figure or equation box (`break_boxes`), which
  is what stops formula glyphs from being glued into a sentence.

Soft hyphenation is repaired: `hyphen-\n ation` becomes `hyphenation`, but
`well-\n known` keeps its hyphen because the continuation starts with a lowercase
letter only in the first case. `join_lines()` also normalises ligatures and the Unicode
minus sign; it never drops a character.

## What the checkers can verify

`tools/selfcheck.py` re-derives two numbers from the model and the raw pages:

- `text_coverage` — kept glyphs / glyphs on the page (whitespace stripped). Reading
  1.00 means nothing was lost; well above 1.0 means text was duplicated, usually by a
  table that was also emitted as body text.
- `reading_order_violations` — a block whose column index goes *backwards* while its y
  moves forward on the same page. Zero is normal; one or two indicate a genuine
  full-width float or a merged table cell; more than that means the gutter detection
  failed on that page.

`mid_sentence_splits` (a block ending without terminal punctuation and the next block
starting lowercase) is reported but not gated, because real papers do break a sentence
across a float.
