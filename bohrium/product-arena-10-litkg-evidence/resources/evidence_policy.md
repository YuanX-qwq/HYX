# Evidence policy

Four rules, enforced mechanically by `scripts/litkg.py::verify_evidence`. A node or
edge that breaks any of them never reaches `result.json`.

1. **Verbatim.** `quote` must be a substring of the paragraph named by
   `(source_id, paragraph_id)` after whitespace normalisation. The comparison is
   `squash(quote) in squash(paragraph)`, i.e. line breaks and double spaces may
   differ, characters may not. A failing item is dropped and listed in `qc.json`.
2. **Locator is the organiser's JATS paragraph id.** The engine never converts a
   page number, offset or PDF layout into a locator. When the publisher file has no
   `<p id>`, `build_demo_corpus.py` assigns `p0001…` in document order and records
   `pid_scheme = "derived_sequential"` in the manifest, in `result.metadata.pid_scheme`
   and in `qc.json`. A derived id is never presented as an original PDF page.
3. **Strength is explicit.** Every item carries one of
   `methods_section`, `author_claim_direct`, `author_claim_abstract`,
   `reported_by_others`, `background_mention`, `metadata`, `name_only`.
   A sentence with a citation and no first person becomes `reported_by_others`; a
   sentence from Introduction/Background becomes `background_mention`. The graph
   never upgrades hearsay into a result.
4. **No cross-paper arithmetic.** Numbers stay inside the paper that reported them.
   `reports` edges carry `value` per source; `conflicts` records that values are not
   pooled. Nothing in the pipeline averages, ranks or "combines" values from the two
   papers.

Two further honesty rules, not machine-checkable, that the skill obeys:

- When a relation cannot be grounded, it is omitted and named in
  `queries[].undetermined` rather than guessed.
- When the input paragraph is unreadable (empty text, broken markup), the item is
  skipped and counted in `qc.dropped`; the run reports `status=partial`.
