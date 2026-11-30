---
name: nanopub-assertion
description: Decompose a scientific paper into atomic assertions, bind each to a minimal quoted evidence span with page and character offsets, attach provenance, run quality checks, and export machine-readable nanopublications (result.json + TriG + CSV + JSONL). Use for 断言拆解、证据绑定、 Nanopublication 生成、科研阅读结构化、claim–evidence 对齐, or whenever a paragraph must become individually verifiable claims instead of one summary field.
version: 1.0.0
metadata:
  entrypoint: tools/nanopub.py
  runtime: python3.11+ (stdlib only; optional pymupdf/pdfminer/pypdf for PDF)
  output_contract: resources/field_dictionary.md
  rules: resources/rules.md
---

# nanopub-assertion

Turns a paper into **one assertion per checkable claim**, each carrying the smallest
quoted span that supports it, a page and character range, provenance down to the
file hash, a confidence basis, and machine-readable exports.

Deterministic and offline. No network, no LLM call inside the skill: the same PDF
and the same version give the same assertions, so a reviewer can re-run it.

## When to use

- A paragraph must be split into claims that can each be judged true or false.
- Each claim needs the exact sentence span (and page) that supports it.
- A downstream program needs structured nanopublications, not prose.
- You must flag unsupported, over-broad, hedged or conflicting claims.

Do not use it to summarise a paper, to translate it, or to judge scientific truth.
It reports what the text says and where; it does not decide whether the paper is right.

## Inputs

`/input/case.json` (or `--case`):

```json
{
  "case_id": "CASE-001",
  "task_id": "product-arena-09-0e8befd4",
  "paper": "paper.pdf",
  "task": "decompose abstract, results and discussion into assertions with evidence",
  "output_contract": ["paper", "nanopublications", "counts", "evidence", "uncertainty"]
}
```

- `paper`: a PDF, or a `.txt` / `.md` file with the paper text. If the key is absent,
  the tool takes the first `*.pdf`, else the first `*.txt`/`*.md`, under `/input`,
  `/app/input` or the working directory (never `task.md` itself).
- `task.md` beside the input is read as a hint only; it never overrides the paper.
- A PDF without a text layer is **refused** (`status: refused`, reason and attempted
  backends recorded). The skill does not OCR and does not invent text.

## Run

```bash
python3 tools/nanopub.py run --case /input/case.json --out /app/output
python3 tools/nanopub.py run --paper paper.pdf --out out      # no case file
python3 tests/selftest.py                                      # contract self-check
```

Everything lands in `--out`:

| file | content |
| --- | --- |
| `result.json` | contract payload (see below) |
| `nanopubs.trig` | TriG: assertion graph + provenance graph + pubinfo graph per nanopublication |
| `nanopublications.csv` | one row per assertion for spreadsheets / downstream joins |
| `assertions.jsonl` | id + assertion + evidence, one JSON object per line |
| `audit.md` | human table: assertion, relation, page, quoted span, confidence, checks |

## Output contract (`result.json`)

Top level: `case_id`, `task_id`, `status`, `results`, `sources`, `uncertainty`,
`changes`, `artifacts`, `metadata`. Field dictionary: `resources/field_dictionary.md`.

`results.paper`: title, authors, year, doi, arxiv, venue, sha256, file, pages.

`results.nanopublications[]`:

- `nanopub_id` — `urn:nanopub:<sha256(paper_sha|assertion_text)>`, deterministic
- `assertion` — `text` (one clause, whitespace-normalised), `subject`, `predicate`
  (controlled vocabulary, see `resources/controlled_vocab.json`), `object`,
  `negated`, `modality` (`asserted`/`tentative`), `conditions[]`, `quantities[]`,
  `universal_quantifier`
- `evidence` — `snippet` (verbatim quote), `page`, `char_span` (flow offsets),
  `offset_in_page`, `scope` (`sentence`/`cross-sentence`), `anchors_present`, `anchors_missing`
- `provenance` — paper, sha256, title, authors, year, doi, arxiv, venue, section, page
- `confidence` — `score` 0.05–0.90, `label`, `basis` (the factors, in words), and an
  explicit note that it is a rubric, not a probability
- `checks[]` — `{code, severity, rule, detail}`

`status`: `success` | `partial` | `refused`. `partial` whenever a blocking check
fires, a sentence has no usable evidence, or provenance lacks DOI/arXiv.

## Method (what each step actually does)

1. **Text**: PyMuPDF → pdfminer → pypdf → `pdftotext`; first backend with >40 chars
   wins. Ligatures and line-break hyphenation are repaired, and every output
   character keeps a `(page, raw offset)` map, so quotes can be checked in the PDF.
2. **Structure**: heading lines give sections; References/Appendix/Acknowledgements
   are excluded; captions and figure labels are dropped rather than glued on.
3. **Atomicity**: sentences split on `。！？` and `.!?` (abbreviation-aware), then at
   `;`, `, and`, `, which`, `，并且/但/而` when both sides carry a verb. A clause with
   no subject or no verb is dropped and counted (`skipped_no_subject`).
4. **Triple**: earliest verb wins (so a subject never swallows a verb), mapped into a
   controlled predicate set; leading `Due to…,` / `On the ImageNet dataset,` become
   conditions, not part of the subject; a passive-form match is flagged, not rewritten.
5. **Evidence**: anchors = subject head + verb as written + object head + every number.
   The window shrinks to the shortest span holding all anchors, then grows back to a
   clause (≥60 chars); a pronoun-only subject pulls the previous sentence in and is
   marked `cross-sentence`.
6. **Checks** (`resources/rules.md`): R1 over-broad, R2 evidence insufficient,
   R3 no verb, R4 direction risk, R5 number without unit, R6 provenance incomplete,
   R7 hedged, R8 negated, R9 numeric conflict, R0 all-clear. Each carries a rule id
   so a reviewer can replay the decision.
7. **Export**: TriG (nanopub schema: assertion / provenance / pubinfo graphs), CSV,
   JSONL, and a Markdown audit table.

## Limits — state them, do not paper over

- Rule-based extraction: roughly one assertion in ten still has a rough subject or a
  generic `relatedTo` relation. `checks` marks these; the audit table is the place to
  confirm, not the JSON alone.
- Claim–evidence matching is lexical (anchor coverage), not entailment. A quotation
  can support the wording and still not support the inference.
- Numbers are copied, not recomputed; `quantities` keeps `value`+`unit` as written.
- One paper per run; cross-paper aggregation is out of scope.
- Tables are read as running text, so cells may produce weak assertions; they are
  filtered by digit density and caption rules, not by layout analysis.

## Failure handling

| situation | behaviour |
| --- | --- |
| no text layer / encrypted PDF | `status: refused`, all attempted backends listed, no fabricated text |
| no paper found | `status: failed`, searched roots listed |
| no assertions extracted | `status: failed` with counts explaining why |
| anchors missing in the span | assertion kept, `NP-EVIDENCE-INSUFFICIENT` (high), `status: partial` |
| two assertions disagree on a number | `NP-NUMERIC-CONFLICT` on both, listed in `results.conflicts` and `uncertainty` |

