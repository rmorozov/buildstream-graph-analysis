# UX-1578: an expensive element's upstream exposure is ranked, cost times the building elements that can trigger it

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R1, R2, R5 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_an_expensive_elements_upstream_exposure_is_ranked.py

## Motivation

On `captures/fdsdk/5ec57a69-incremental-b4j4-47211049173` (L: target spirv-llvm-translator, cut llvm, EPYC 9V74 4/2 cores), `bga blast components/llvm.bst` says "Rebuilds 2 elements"; the review-build cost runs the other way: llvm takes 103 upstream elements, 80 that build, each a trigger for 2.3 h on this host. "Elements that pull in the most" ranks by count, unweighted by the puller's own duration, and the never-read check sets `public-stacks/runtime-minimal.bst` aside as aggregating, so which of the 80 llvm reads is unexamined.

Write-up: project folder `outsider-walk-2026-12-04/outsider-walk-round4.md`.

## Decomposition

Surfaces: Key Findings; `bga blast`. Input classes: incremental; cold; element behind a stack.

## Required Fix

Rank elements by own duration × upstream building elements and print the top three in Key Findings; `blast` names an element's upstream triggers count beside its downstream.

## Out of Scope

The transitive never-read check through stacks (a row of its own when this lands).

## Acceptance Test

On L llvm ranks first with 80 triggers × 2.3 h; a fixture where a short element has the widest closure ranks below a long one; a mutation to count-only reddens it.

## Decision

```text
Route:     new bga/exposure.py ranks measured elements by own duration x upstream building elements
           (`compute_reachability` closure, `sources.split_by_kind`, stacks not triggers); the analyzer publishes
           `signals.upstream_exposure` (top 3); a Key Finding prints it when a measured element has building upstream;
           `blast.answer` publishes `upstream_building_count` and the text prints it beside "Rebuilds"
Rejected:  re-ranking fan-in-ranking (UX-478 reads no durations by design); counting stacks
Files:     bga/exposure.py (new); bga/analyzer.py; bga/findings.py (~2203); bga/provenance.py; bga/schemas.py;
           bga/blast.py (`answer` ~455, `format_blast_text` ~709); goldens regenerated;
           tests/unit/test_an_expensive_elements_upstream_exposure_is_ranked.py
Guard:     that file - 10 s with 20 upstream ranks below 1,000 s with 5; a stack is not counted; blast prints the count
Mutation:  rank by upstream count alone - reds
Class:     product
Invariant: none
Split:     track D
Question:  none
```

## Outcome

Gap measured (L: `bga blast components/llvm.bst L/run`; `bga analyze L/run --plane2 L/native-report.json`, before):

```text
  Rebuilds 2 elements of 161 in this build
  (Key Findings: no line names llvm; "Elements that pull in the most" ranks by upstream count, durations unread)
```

Close measured (same commands):

```text
  Rebuilds 2 elements of 161 in this build
  Built on 80 upstream elements that build, each a trigger to rebuild it
  80 upstream elements that build under components/llvm.bst, each a trigger for its 2.3 h
    components/llvm.bst: 80 upstream elements that build × 2.3 h = 182.0 h
    components/spirv-llvm-translator.bst: 126 upstream elements that build × 2.9 min = 6.1 h
```

D, for the unchanged shape: `components/_private/cmake-stage1.bst` 76 × 32.4 min first, then gcc-base 73, openssl 75.
Guard: 6 passed (a run with no BUILD task ranks nothing; reddened by `not built or u in built`: 1 failed, 5 passed).
`fixing-guide.md` §6 maps `bga/exposure.py`; `test_the_loop_stays_fast` ceiling max 230 -> 232 (two new test files in 1575/1578). Goldens regenerated (`dev_refresh_analysis.py --write`, both): one `upstream-exposure` finding and its provenance claim.

Deviations from the Decision: the rows live on `AnalysisResult.upstream_exposure` (declared in `ANALYSIS_ADDITIONS`),
not `signals.upstream_exposure`, and the finding's evidence is empty - a signal or an evidence table is a page section
and a published key, and cost the labels inventory, 658-key count, reader map and two budgets for data the finding's
detail already prints. `bga/exposure.py` prunes by duration x all-upstream before counting building ones (the unpruned
walk added 0.7M calls at 1,500 elements, over `test_diagnostics_performance`'s 5.4M bound). Budgets moved on a measurement:
data half 105,000 -> 107,000 (macro_micro 106,271), words 14,200 -> 14,400 (14,201), styleguide row and
json-contracts.md (`upstream_building_count`, 658 keys) and README's "110 lines" follow.

| Mutation | Reddened | Count |
|---|---|---|
| rank by `upstream_building` alone (bound and sort) | ranking, stack, title, pruned-walk | 4 failed, 1 passed |
| count every upstream element (stack counted) | test_a_stack_is_not_a_trigger, title | 2 failed, 3 passed |
| `blast` `upstream_building = 0` | test_blast_prints_what_builds_beneath_the_element | 1 failed, 4 passed |

**Codex review** (#366 at 738ff096, P2): the bound read `len(upstream.get(uid))`, decoding and caching every measured
element's ancestor set before pruning. It now reads `upstream.count(uid)`, the bitset's popcount; only survivors decode.

```text
$ PYTHONPATH=. python3 repro1578.py    (3,000-element chain, equal durations, manual kinds, under tracemalloc)
738ff096:   time=7.079s retained=252.9MiB peak=253.5MiB decoded_sets=3000
this fix:   time=0.016s retained=0.5MiB   peak=1.0MiB   decoded_sets=3      (same three rows, 2999/2998/2997)
```

Guard: `test_the_bound_decodes_only_the_elements_that_survive_pruning` (400-element chain: the decoded uids are the
three returned), beside the unchanged pruned-walk test; 7 passed.

| mutation | reddened | count |
|---|---|---|
| the bound reads `len(upstream.get(uid) or ())` again | the decode guard | 1 failed, 6 passed |

Re-review at 5f21e1f0 (P2): structural reachability counted a runtime-only dependency as a trigger. The ranking and
`blast`'s "Built on" count now read `compute_rebuild_triggers`, BuildStream's cache-key relation: the build scope (build
dependencies and their runtime closure), recursively - every element with a path whose last edge is a build edge, one
pass over the structural bitsets; the popcount bound stands. `lib -runtime-> app` (app 100 s): 1 trigger, 100 s -> no
row, blast 0; `lib -runtime-> app -build-> top`: top 2 (app, lib), app 0. L unmoved: llvm 80 x 2.28 h = 182.0 h,
spirv-llvm-translator 126. Goldens unmoved (`dev_refresh_analysis.py`: 0 of 2 disagree). `tools/bst_rebuild_set.py`
closes over build edges only and under-counts the same way: UX-1688.

| mutation | reddened | count |
|---|---|---|
| `upstream_exposure` reads `compute_reachability(graph)[1]` again | runtime-only; build-scope | 2 failed, 8 passed |
| `blast.answer` reads `compute_reachability(graph)[1]` again | runtime-only; build-scope | 2 failed, 8 passed |
| the runtime closure under build deps dropped (build-edge closure) | build-scope | 1 failed, 9 passed |
| `compute_rebuild_triggers` returns the structural upstream | runtime-only; build-scope | 2 failed, 8 passed |
