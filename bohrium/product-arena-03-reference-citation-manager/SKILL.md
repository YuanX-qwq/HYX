---
name: reference-citation-manager
description: Audit and repair citations between a manuscript and its reference library — place missing citations on the claim sentence, renumber after insert/delete/reorder, merge duplicate records (DOI / preprint / bilingual), render GB/T 7714-2015 or APA 7, and check claim-reference consistency. Use when a task involves 参考文献、引用、文献去重、编号重排、GB/T 7714、APA、BibTeX/RIS/CNKI 文献库 or a citation audit report.
version: 1.0.0
metadata:
  entrypoint: scripts/refcite.py
  runtime: python3.11+ (standard library only)
  output_contract: resources/output_contract.json
---

# reference-citation-manager

Deterministic, offline citation management for a manuscript + a reference library.
No network access is required or used: DOI checks are **shape and registrant-prefix
checks**, not online resolution. Say so in any report you produce.

## When to use

- A claim sentence in the manuscript has no citation and needs one placed correctly.
- Inserting/deleting/reordering references broke numbering, or body markers disagree
  with the reference list.
- The library contains duplicates (same DOI, same title, preprint vs published,
  Chinese and English versions of the same paper).
- The reference list must be rendered in GB/T 7714-2015 or APA 7.
- You must report, per citation, whether the cited record actually supports the claim.

## Inputs

A case file (or the equivalent flags):

```json
{
  "case_id": "CASE-001",
  "task_id": "product-arena-03-429cc14d",
  "manuscript": "manuscript.md",
  "library": "library.bib",
  "target_style": "GB/T 7714-2015",
  "library_format": "bibtex"
}
```

- `manuscript`: Markdown or LaTeX (`.md`, `.tex`). Citations may be `[@key]`,
  `\cite{key}`, or legacy numeric `[3]` / `[3-5]`.
- `library`: BibTeX (`.bib`), RIS (`.ris`), or CNKI-style plain text lines
  (`[1] 作者. 题名[J]. 刊, 年, 卷(期): 页.`). Format is auto-detected.
- `target_style`: `GB/T 7714-2015` (default) or `APA`.
- If the case file omits paths, the tool looks for the first `*.md`/`*.tex` and the
  first `*.bib`/`*.ris` under the case directory.

## Run

```bash
python3 scripts/refcite.py run --case case.json --out out
python3 scripts/refcite.py run --case case.json --out out --style APA
```

Everything is written under `--out`:

| file | content |
| --- | --- |
| `result.json` | the contract payload (see below) |
| `manuscript_revised.md` | manuscript with placements applied and markers renumbered |
| `references.md` | numbered reference list in the target style |
| `references_formatted.json` | per-record formatted entry + number + doi + status |
| `library_merged.bib` | de-duplicated library, merged fields kept |
| `audit.html` / `audit.json` | claim × reference evidence table |

`status` is `success`, `partial`, or `failed`. `partial` means at least one blocking
finding: a dangling key, an out-of-range numeric marker, or a metadata error
(fabricated-looking DOI prefix, impossible year, overlapping pages).

## What the pipeline does

1. **Parse** BibTeX (brace-aware scanner, nested `{}` supported), RIS, or CNKI lines.
2. **De-duplicate** with union-find, in this order: `R-DOI` (case-insensitive, `https://doi.org/`
   stripped) → `R-PREPRINT` (arXiv/preprint marker on exactly one side, same first author,
   title similarity ≥ 0.80) → `R-TITLE-NORM` (identical normalised title, same or unknown
   first author) → `R-TITLE-FUZZY` (similarity ≥ 0.92, same first author, year gap ≤ 1) →
   `R-BILINGUAL` (one CJK and one Latin title, same first author, concept-bridge overlap ≥ 0.18).
   Same title with **different** first authors is explicitly **refused** and recorded as
   `R-TITLE-SAME-AUTHOR-DIFF`. The survivor is the record with the most complete fields;
   missing fields are backfilled with `field_provenance` recording where each came from.
3. **Place** citations: a sentence is a claim when it matches the cue table
   (`显著/表明/显示/证明/发现/优于/降低/提升/首次/已有研究/…41%/p<0.05`,
   `significant/outperform/first/novel/we show/p≤0.05/n=…`). The marker goes at the
   **end of the cue's clause**, before the comma or full stop — never at paragraph end,
   never mid-word. One claim gets one source unless a second record is within 0.02.
4. **Repair** a citation stranded on a paragraph's closing sentence: it is moved to the
   cue sentence that actually makes the claim (`placement: moved-from-paragraph-end`).
5. **Renumber** in reading order across `[@key]`, `\cite{}` and numeric markers; compress
   runs to `1-3`; append uncited records after the cited ones; record dangling keys and
   out-of-range numbers instead of silently reusing them.
6. **Render** GB/T 7714-2015 or APA 7 (type labels `[J]/[C]/[M]/[D]/[R]/[EB/OL]`,
   ≤3 authors listed, `等`/`et al` beyond that, DOI retained).
7. **Audit** every claim × reference pair: `strong ≥ 0.34`, `weak ≥ 0.16`,
   `mismatch < 0.08`, otherwise `undetermined`, with the token-overlap evidence string.

## Output contract

`result.json` top level:
`case_id`, `task_id`, `status`, `results`, `sources`, `uncertainty`, `changes`,
`artifacts`, `metadata`.

`results` holds `citations`, `reference_list`, `dedup`, `refused_merges`,
`consistency_checks`, `metadata_issues`, `renumbering`, `format_notes`.
Field-level schema: `resources/output_contract.json`.

## Limits — state these, do not paper over them

- DOIs are **not** resolved online; a DOI can look well-formed and still not exist.
  Records are labelled `verified_shape`, never `verified_online`.
- Claim–reference matching is lexical (token overlap plus a small CJK↔English bridge
  table). A `strong` score means the wording overlaps, not that the experiment supports
  the claim; a low score is a prompt for human reading, not a verdict.
- Placement is rule-based on the cue table; a claim without any cue is left untouched and
  reported under `uncertainty`.
- Renumbering a legacy numeric marker only works within the original library order; an
  out-of-range number is reported, never guessed.
