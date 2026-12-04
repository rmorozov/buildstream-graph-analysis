# UX-1575: a two-element incremental rebuild does not read as a mesh of near-equal chains

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_small_rebuild_set_does_not_read_as_a_mesh.py

## Motivation

On `captures/fdsdk/5ec57a69-incremental-b4j4-47211049173` (L: target spirv-llvm-translator, cut llvm, EPYC 9V74 4/2 cores) (2 rebuilt, 159 cached), Key Findings says "61.5% of elements have zero slack, 95 off the critical path — a mesh of near-equal chains" and "In this order: components/llvm.bst (2.9 min) -> components/spirv-llvm-translator.bst (0 ms)", numbers no reader can place.

Write-up: project folder `outsider-walk-2026-12-04/outsider-walk-round4.md`.

## Decomposition

Surface: slack and ordering lines in Key Findings. Input classes: cold run; incremental with a 2-element rebuild set; incremental with a wide set.

## Required Fix

Slack, the mesh line and the ordering are computed over the elements this run built; the ordering's parenthetical is named.

## Out of Scope

Cold-run wording.

## Acceptance Test

On L the mesh line is absent and the order line names what its number is; a mutation counting cached elements reddens it.

## Decision

```text
Route:     the analyzer computes `zero_slack_share` over elements with a BUILD task in this run
           (`cache_effectiveness.built_elements`); `_zero_slack_off_path` filters the same set, so provenance's
           `_mesh_rule` follows unchanged; the order line's parenthetical becomes "build X after it"
Rejected:  filtering only in findings.py (published share and the claim would disagree); hiding the line on incremental
           runs (a wide incremental set can be a real mesh)
Files:     bga/analyzer.py (~1655); bga/findings.py (~1077-1100, ~1895-1913); bga/schemas.py;
           tests/unit/test_a_small_rebuild_set_does_not_read_as_a_mesh.py
Guard:     that file - two built elements in a chain plus ten cached zero-slack ones print no mesh-graph and an order line
           naming "build ... after"; the diamond fixture still reads two chains
Mutation:  count cached elements in the share or the off-path count - reds
Class:     product
Invariant: none
Split:     track D
Question:  none
```

## Outcome

Gap measured (`bga analyze L/run --plane2 L/native-report.json`, before):

```text
61.5% of elements have zero slack, 95 off the critical path — a mesh of near-equal chains
In this order: components/llvm.bst (2.9 min) -> components/spirv-llvm-translator.bst (0 ms)
```

Close measured (same command): `100.0% of elements have zero slack, all on the critical path — a saving is worth its own duration`
(chain-graph, 2 built of 161; the title now names its population: "2 of 2 built elements (100.0%) have zero slack, ..."); `In this order: components/llvm.bst (build 2.9 min after it) -> components/spirv-llvm-translator.bst (build 0 ms after it)`.
Guard: 6 passed (no BUILD task: no claim; the title names built elements). A run with no BUILD task has no zero-slack share. Goldens regenerated with `dev_refresh_analysis.py --write` (both: mixed_task_kinds, with_timeline):
share 0.75 -> 1.0, the order line, and `read_edges: 0` (UX-1574's evidence field, not yet refreshed in that commit).
Sibling tests moved with the wording: test_headline_points_at_the_time, test_the_order_says_why_it_is_not_the_table;
`built_uids` joins ANALYSIS_ADDITIONS in test_every_part_has_a_guard.

| Mutation | Reddened | Count |
|---|---|---|
| share counts cached elements (`built_slack = slack`) | test_restores_with_slack_do_not_dilute_the_rebuild_set | 1 failed, 3 passed |
| no-BUILD fallback to all elements restored | test_a_run_with_no_build_task_makes_no_zero_slack_claim | 1 failed, 5 passed |
| title says "% of elements" | test_the_headline_names_its_population | 1 failed, 5 passed |
| off-path count counts cached elements (drop `uid in built`) | test_restored_elements_do_not_make_a_two_element_rebuild_a_mesh | 1 failed, 2 passed (before the 4th test) |
