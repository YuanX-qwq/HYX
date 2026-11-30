# Conventions

## Run contract

- Input: `/input/case.json` (+ `task.md` if present), working dir `/app/work`,
  outputs `/app/output`. The orchestrator accepts any directory layout as long as
  `case.json` points at it.
- `case_id` is copied verbatim; it is never regenerated, normalised or truncated.
- One case = one graph. Two papers live in the same graph; `source_id` disambiguates.

## Identifiers

- Node ids are `prefix:slug`, prefix per type (`s: a: m: d: k: t: x: c:`). Dataset ids
  also carry the source slug (`d:paper-primary:human-pancreas`) because datasets are
  never merged across papers.
- Edge ids are `R0001…` in creation order. Stage-1 ids are never renumbered when a
  second paper is added, so an incremental diff is meaningful.
- Evidence is never an id: every item inlines `source_id`, `paragraph_id`, `quote`.

## File budget

≤50 UTF-8 text files, ≤500 KB each, ≤2 MB total, no symlinks. `execution/results/demo/`
is kept to the small text outputs; the corpus is stored once, not duplicated.

## Honesty rules

- `status` is `success` only when every QC check passes and no quote failed
  verification.
- Anything unreadable, unverified or contradictory is listed in `uncertainty` with an
  `action_required`.
- No benchmark score, model name or runtime is invented; `metadata.runtime` is the
  actual interpreter string and `metadata.generated_at` the actual local time.
