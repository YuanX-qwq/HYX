# A Synthetic Probe for Two-Column PDF Extraction

*Layout Probe Group  <probe@example.org>*

> source: `sample.pdf` · 3 pages · body font 10.0pt


<!-- page 1 -->

A Synthetic Probe for Two-Column PDF Extraction  [p1 b001 -]

Layout Probe Group  <probe@example.org>  [p1 b002 -]

# Abstract  [p1 b003 s1]

given without needing the original manuscript.  [p1 b004 s1]

# 1  Introduction  [p1 b005 s2]

Two-column text is the common case in scientific publishing and the common failure case in extraction. A text stream reader walks the glyph order the producer wrote, which often alternates between columns, so a paragraph is reassembled from two unrelated sentences. The fix is geometric: find the gutter, split the page into bands, then read each band column by column.  [p1 b006 s2]

Furniture is the second hazard. Running heads and page numbers repeat on every page and, once merged into the body, they appear inside the first sentence of each section. A repetition test across pages separates furniture from content without guessing from the font size alone.  [p1 b007 s2]

We describe a synthetic two-column document whose only purpose is to expose layout defects in PDF extraction. The page carries a running head, a page number, a ruled table with a merged header cell, and one numbered equation. Every element has a known position, so a parser can be scored against the page it was  [p1 b008 s2]


<!-- page 2 -->

The parser keeps each line as a rectangle with its Coverage is measured as kept glyphs over glyphs on font size and direction, detects the vertical gutter, the page. A value near one means the body, and orders lines inside each horizontal band. captions, footnotes and references all survive; a Paragraph breaks come from leading and from value well above one means something was emitted first-line indents; a table or a figure ends the band so twice, usually a table that was also treated as body formulas are never spliced into prose. text.  [p2 b009 s2]

Table 1: Small models compared.  [p2 b010 s2]

The same geometry makes a table checkable: rows and columns are rebuilt from the cell rectangles, merged cells keep their span, and a caption is bound to the table it describes.  [p2 b011 s2]


<!-- page 3 -->

# 2  Method  [p3 b012 s3]

The residual form keeps the identity path intact and the loss below is the one reported in every ablation that follows.  [p3 b013 s3]

Equation (1) mixes a Greek lambda, a norm symbol and a superscript so the special-character path is exercised as well as the script path.  [p3 b014 s3]

# References  [p3 b015 s4]

> [footnote [p3 b016 s4]] [1] He, K. et al. Deep residual learning for image recognition. CVPR 2016. [2] Vaswani, A. et al. Attention is all you need. NeurIPS 2017. [3] Ho, J. et al. Denoising diffusion probabilistic models. NeurIPS 2020.

## Tables

### Table 1 [p2 t01]

*Table 1: Small models compared.*

**Table 1: Small models compared.**
| Model |  | Top-1 | Top-5 |
| --- | --- | --- | --- |
| ResNet-50 | 25.6M | 76.1 | 92.9 |
| ViT-B/16 | 86.6M | 77.9 | 93.7 |
| Ours | 31.0M | 78.4 | 94.1 |

## Equations

- **Eq. 1 (1)** [p3] `L = ( y - yhat )² / n + lam (1)`

## References (3 entries)

[1] He, K. et al. Deep residual learning for image recognition. CVPR 2016.  [p3]

[2] Vaswani, A. et al. Attention is all you need. NeurIPS 2017.  [p3]

[3] Ho, J. et al. Denoising diffusion probabilistic models. NeurIPS 2020.  [p3]
