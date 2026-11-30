# Alignment policy

The skill never "aligns because the strings look similar". Every decision is one of
four recorded actions.

| action | when | id effect |
| --- | --- | --- |
| `merge_within_source` | same source, one name is the qualified form of another (`Human pancreas` ← `pancreas`) and no distinct cohort is reported for the short form | short id absorbed into the qualified node |
| `merge_alias_expansion` | a parenthetical definition in the same paragraph binds acronym and expansion (`adjusted Rand index (ARI)`) | both surfaces on one node |
| `merge_cross_source` | **only** for `metric`, `task`, `method`; identical normalised surface form; no source-specific qualifier | later node absorbed into the primary-paper node, ids of stage 1 preserved |
| `do_not_merge_type_collision` | one surface form used as two different types (`COBRA` the method vs a dataset named COBRA) | both nodes stay, ids are namespaced by type (`m:` vs `d:`) |

## What is never merged across papers

- `dataset`, `sample`, `study`, `claim`, `author` — full stop. Shared names on these
  types become a `same_name_as` edge plus a `conflicts` record with the reason.
- Any pair where the two papers report different cohorts, accessions, cell counts,
  donors or preprocessing. The demo shows the intended behaviour: `Human pancreas`
  (five public sources) and `Pancreas` (two private batches) produce

  > kept as two dataset nodes linked by same_name_as; not merged

## Why the type split matters

A generic method term is a *kind*, not an *instance*. Two papers using "Harmony"
did not share an embedding, a parameter set or a dataset; they shared a named
procedure. Merging the method is therefore allowed and useful, while merging their
datasets, samples or metric values is not. The `conditions` field on every edge and
the `values_not_pooled` conflict keep that distinction visible.

## Budget

Alignment is bounded: no transitive closure, no similarity threshold, no
embedding-based clustering. A reviewer can replay every decision from the
`alignments[]` records because each one quotes the paragraph that motivated it.
