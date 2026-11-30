# litkg-evidence — evidence-bound literature knowledge graph

A runnable skill for the Bohrium challenge **阅读15｜文献知识图谱构建**
(`product-arena-10-760d1a0b`). It takes two independent papers and returns one graph in
which **every node and every edge can be walked back to a JATS paragraph id and a
verbatim quote**, plus the queries that were actually run over it.

The design choice that drives everything else: extraction is *precision first*. The
engine would rather miss a mention than emit a node it cannot ground in an exact text
span. What it misses is reported, not filled in.

## Install

```bash
# no dependencies beyond the Python standard library (>=3.10)
git clone <repo> && cd litkg-evidence
python3 tests/selftest.py      # 6/6 checks, ~3 s, no network
```

## Run on a case

```bash
python3 scripts/run_case.py --case /input/case.json --out /app/output
```

Outputs: `result.json`, `kg.json`, `nodes.csv`, `edges.csv`, `kg.graphml`, `kg.cypher`,
`kg.html`, `queries.json`, `qc.json`, `incremental_diff.json`.
Optional curation round (see below):

```bash
python3 scripts/run_case.py --case /input/case.json --out /app/output \
    --decisions /app/work/decisions.json
```

## Measured on the shipped demo (two real CC-BY papers)

Corpus: COBRA (*Bioinformatics* 2026, `10.1093/bioinformatics/btag660`) and BERMAD
(*Bioinformatics* 2024, `10.1093/bioinformatics/btae127`), 84 + 57 paragraphs, both
Open Access. Reproduce with `python3 src/run_demo.py`.

| metric | value |
| --- | --- |
| status | `success` |
| nodes / edges | 103 / 44 |
| nodes by type | author 59, method 21, dataset 8, claim 7, metric 5, study 2, sample 1 |
| alignment records | 12 (5 alias expansion, 4 within-source, 3 cross-paper) |
| conflicts preserved | 1 (same dataset name, different cohorts) |
| queries executed | 6 (4 with evidence-bearing rows): Q1 1 / Q2 2 / Q3 1 / Q4 0 / Q5 2 / Q6 diff |
| quotes checked / failed | 147 / 0 |
| QC checks passed | 10 / 10 |
| incremental update | stage-1 72 nodes → 103, 95.8 % of stage-1 ids preserved |
| wall time | 2.9 s (900 s budget) |

Q4 returning **zero rows is the honest answer** for this pair: neither paper states a
comparison direction next to a competitor name in one sentence, so the run reports
`undetermined` instead of inventing a winner.

## What the demo actually demonstrates

- **抽得准** — 21 methods, 8 datasets, 5 metrics, 7 claims, all with a quote that is a
  substring of the cited paragraph. One curation round removes five sentence
  fragments (`GTp2`, `CD14`, `Bayes`, …) and retypes six nodes (`ASW` → metric,
  `Jurkat` → sample, `Tabula` → dataset). Curation may only delete or retype; adding a
  node requires its own quote.
- **连得对** — `uses` / `compares_with` / `cites_as_background` are separate relations.
  Q1 shows the bite: paper A *uses* Harmony in its methods section, paper B only
  *mentions* Harmony in related work. Co-occurrence is visible, but labelled as such.
- **对得齐** — `Human pancreas` (five public sources) and `Pancreas` (two private
  batches) share a name and stay two nodes linked by `same_name_as`, with a
  `conflicts` record: *no shared accession, sample list or preprocessing is reported*.
  Same for `PBMC` (Zheng 2017 vs Kang 2018) once both are extracted.
- **查得到、回得去** — six queries executed on the built graph, every asserted row
  carries `source_id` + `paragraph_id` + quote; `kg.html` renders the whole graph with
  quotes next to each row.

## Layout

```
SKILL.md                     what the agent reads: contract, workflow, decision rules
scripts/litkg.py             ingestion, graph, alignment, verification, queries, exports
scripts/extract2.py          two-pass candidate extraction (collect → gate → commit)
scripts/run_case.py          case orchestration → result.json
scripts/build_demo_corpus.py publisher JATS XML → case input (documented id scheme)
src/run_demo.py              reproduction of the shipped run + audit trail
tests/selftest.py            6 property checks on a synthetic two-paper corpus
resources/                   output contract, evidence / alignment policy, query catalogue
schemas/kg.schema.json       structural validation of result.json
examples/demo/               real two-paper corpus + outputs of the shipped run
examples/decisions.json      the one curation round used above
execution/, trace/           run log, summary and 13-step typed trace
```

## Known limits (not hidden in the numbers)

1. **Method recall depends on cues.** A capitalised tool name is only committed when it
   is defined parenthetically, appears next to a method word, or repeats in method
   context. Lower-case tool names without a definition (e.g. `limma` in running text)
   can be missed.
2. **Claims are capped** at six per paper, first-person findings only.
3. **No numeric inference.** Values are copied per source; nothing is averaged, ranked
   or reconciled across papers. Conflicts stay conflicts.
4. **Derived paragraph ids are labelled.** If a publisher file has no `<p id>`, ids are
   assigned in document order and marked `pid_scheme=derived_sequential` in the
   manifest, `result.metadata` and `qc.json`. A derived id is never presented as an
   original PDF page.
5. **Entity types beyond the eight** (e.g. database resources such as DisGeNET) are
   dropped rather than forced into a wrong type.

## Determinism

Two runs on the same input produce identical node ids, edge triples and counts; only
`metadata.generated_at` changes. `tests/selftest.py::T6` asserts this, which is what
makes the platform's three repetitions comparable.

## License / provenance

Code: MIT. Demo corpus: the two articles are Open Access under CC BY; DOIs, authors and
licence strings are kept in `examples/demo/input/corpus-manifest.json`.

