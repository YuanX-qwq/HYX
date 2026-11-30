# Query catalogue

All queries are executed by `scripts/litkg.py::run_queries` against the graph that was
just built — none is a canned answer. Every row that asserts a fact carries
`source_id`, `paragraph_id` and a verbatim `quote`.

| id | question | proves | failure mode when the graph cannot answer |
| --- | --- | --- | --- |
| Q1 | Which methods appear in both papers, and under what conditions was each used? | cross-paper overlap without pooling conditions; role tags distinguish `uses` from `cites_as_background` | `undetermined: no method term occurs as a committed node in both sources` |
| Q2 | What value does each paper report for a shared metric, and can those values be combined? | numbers with provenance; `pooled_value` is always `null` | `undetermined: no metric value bound to a study` |
| Q3 | Do identically named datasets in the two papers refer to the same data? | blocks false merging; returns the `same_name_as` evidence from both sides | `undetermined: no dataset name is shared across the two papers` |
| Q4 | Which method does each paper claim to outperform, in what direction and under what condition? | directional claims only when a sentence states direction | `undetermined: no sentence states a comparison direction between two committed method nodes` |
| Q5 | Which relations are unresolved, conflicting, or only background hearsay? | the honesty surface: conflicts, `values_not_pooled`, background-only mentions | `undetermined: no conflict or background-only relation detected` |
| Q6 | What changed when the second paper entered the graph? | incremental update: added ids, preserved ids, merges, new conflicts | only emitted when two stages exist |

## Reading a query result

```json
{
  "id": "Q1",
  "query": "Which methods appear in both papers, ...",
  "executed": true,
  "results": [{"method": "Harmony", "per_study": [
      {"source_id": "s:paper-primary", "role": "uses", "paragraph_id": "p0018", "quote": "..."},
      {"source_id": "s:paper-secondary", "role": "cites_as_background", "paragraph_id": "p0007", "quote": "..."}]}],
  "evidence": [{"source_id": "...", "paragraph_id": "...", "quote": "..."}],
  "undetermined": []
}
```

`role` is the edge relation, so a reviewer can see immediately that the second paper
only *mentioned* Harmony in its related-work paragraph instead of using it. That is
exactly the difference between co-occurrence and direct evidence.
