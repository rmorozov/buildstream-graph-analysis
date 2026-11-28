# UX-1400: `compare` says what changed in the graph and what the host did

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R4, R8 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_compare_names_the_graph_edit_and_the_host_drift.py`

## Motivation

`bga compare 953683fb-cold-b4j4-36850726112 783dba2b-cold-b4j4-45353008659 --allow-mismatch` says REGRESSED +6.6% and lists openssl
+684 s, cmake-stage1 +633 s, icu +394 s. It does not say the declared graph lost `openssl → cmake-stage1` between the runs, that
every gcc element grew a uniform +8% (host speed), or that the three outliers are ×1.4–1.9 against it. It warns "cross-host" over a
6 MB RAM difference on the same CPU model and topology.

## Decomposition

Input classes: same graph; edges added or removed; uniform drift; outliers. Surfaces: `bga/compare.py` (element_diff, host
comparison), its text and JSON.

## Required Fix

`compare` prints the declared-edge diff, and each element's residual after the median per-element ratio; host class keys on CPU
model and core topology, so a few MB of RAM is not a cross-host comparison.

## Out of Scope

The producer-contract refusal (v6 → v7) on older captures; the noise band.

## Acceptance Test

On the two captures above: the edge diff names `components/openssl.bst -> components/_private/cmake-stage1.bst` removed, the median
ratio reads 1.05–1.10, openssl/icu/cmake-stage1 lead the residuals, and no cross-host warning prints. Synthetic guards for each; a
mutation per clause reddens one.

## Decision

```text
Route:     `compare_runs` keeps the baseline dependencies; `_compare_results` publishes `edge_diff` {removed, added,
           retyped} keyed on (predecessor, successor); `_element_deltas` publishes `median_ratio` over rows in both runs
           and per row `residual_us = cand - median_ratio x base`; text "Which Elements Changed" prints both; host class
           keys on cpu_model, cpu_count and memory rounded to the nearest whole GiB (Ruslan's call 2026-11-28;
           nearest, not floor: see the Outcome); physical_cores recorded, not keyed
Measured:  run/graph.json carries 699 declared edges; A vs C: removed openssl->cmake-stage1, added
           python3-packaging->python3-wheel, retyped runtime-minimal->python3-wheel; median 1.0846 (n=105); residuals
           openssl +621 s, cmake-stage1 +500 s, icu +355 s, next +27 s; both hosts key to 16 GiB
Rejected:  physical_cores in the key (absent on 0.5.0 captures - absent-is-different makes this pair cross-host);
           graph-declared.json (outside the run dir); mean ratio (outliers pull it)
Files:     bga/compare.py, bga/report/text.py, bga/schemas.py (compare/v2 additive), bga/hostinfo.py, bga/store_aggregate.py,
           docs/design/architecture.md, tests/unit/test_compare_names_the_graph_edit_and_the_host_drift.py
Guard:     that file - a removed edge is named; uniform x1.08 + one x1.9 outlier gives median 1.08 and the outlier ranks
           above a larger raw delta; manifests 6 MB apart are `same`, 16 vs 64 GiB and a cpu_count change `different`
Mutation:  diff candidate edges against themselves; `residual_us = delta_us`; compare raw memory_bytes - each one clause
Class:     product
Split:     track A host (hostinfo, store_aggregate), track B edges+residuals (compare, text, schemas, architecture)
Question:  RAM bucket vs drop - Ruslan chose the whole-GiB bucket 2026-11-28; R4: this pair stops being refused under --fail-on-*
```

## Outcome

**Gap measured** (`PYTHONPATH=. python3 -m bga.cli compare <953683fb>/x/run <783dba2b>/x/run --allow-mismatch`, at `d80f63af`):

```text
Which Elements Changed:
  80 grew, 16 shrank (per-element deltas are not noise-banded)
  components/openssl.bst: +684.20s (746.75s -> 1430.95s)
  components/_private/cmake-stage1.bst: +632.90s (1565.70s -> 2198.60s)
  components/icu.bst: +394.30s (466.90s -> 861.20s)
  bootstrap/gcc.bst: +204.75s (2411.65s -> 2616.40s)
  Caveat: at least one run's confidence is below the 'high' band - treat this comparison with caution.
  Warning: Cross-host comparison: these runs were measured on different machines (memory: 16765681664 vs 16759390208). ...
```

**Close measured**, same command:

```text
Which Elements Changed:
  Declared graph: 1 removed, 1 added, 1 retyped (699 -> 699 edges)
    removed components/openssl.bst -> components/_private/cmake-stage1.bst (build)
    added components/_private/python3-packaging.bst -> components/_private/python3-wheel.bst (runtime)
    retyped public-stacks/runtime-minimal.bst -> components/_private/python3-wheel.bst (build -> runtime)
  80 grew, 16 shrank (per-element deltas are not noise-banded)
  Median per-element ratio x1.085 over 105 elements of 1 s or more in both runs; ranked by the residual beyond it
  components/openssl.bst: +684.20s (746.75s -> 1430.95s), residual +621.03s
  components/_private/cmake-stage1.bst: +632.90s (1565.70s -> 2198.60s), residual +500.44s
  components/icu.bst: +394.30s (466.90s -> 861.20s), residual +354.80s
  bootstrap/base-sdk/perl.bst: -8.20s (473.85s -> 465.65s), residual -48.29s
```

`--format json`: `host_comparison` `{"status": "same", "differing": []}`, `comparability_warning` null, `low_confidence` false,
`element_deltas.median_ratio` 1.0845986984815619 over `median_ratio_n` 105; no cross-host line and no confidence caveat print.

| mutation | red (both guard files, 39 tests) |
|---|---|
| `_edge_diff(candidate, candidate)` | `test_a_removed_edge_is_named` and the three no-graph/null-type tests (4 failed, 35 passed) |
| an empty edge list is a graph (`is None` checks) | `test_a_side_with_no_edges_is_no_graph_not_every_edge_added` (1 failed) |
| no-graph branch dropped (`if False:`) | the empty-side and missing-graph tests (2 failed) |
| null `dependency_type` joined raw | `test_a_null_dependency_type_reads_unknown` (1 failed) |
| `residual_us = delta_us` | `test_the_outlier_ranks_above_a_larger_raw_delta` (1 failed) |
| zero baseline admitted (`>= 0`) | `test_zero_sub_second_and_one_sided_rows_stay_out_of_the_median` (1 failed, ZeroDivisionError) |
| presence filter dropped | the same test (1 failed, TypeError) |
| `MEDIAN_MIN_BASELINE_US = 1` | the same test (1 failed, median 1000) |
| no minimum n (`if ratios`) | `test_under_five_elements_ranks_by_raw_change_and_says_why` (1 failed) |
| `statistics.mean` (Rejected) | the median, sub-second and outlier tests (3 failed) |
| `memory_key` returns raw bytes | four `TestTheHostKey` tests and the store's `test_memory_groups_by_the_keyed_gib_not_raw_bytes` (5 failed) |
| floor, not nearest | the 16 GiB - 1 MB test, the unknown-memory text, the store test (3 failed) |
| unknown memory printed `None GiB` | `test_unknown_memory_reads_unknown_not_none_gib` (1 failed) |
| `host_class` reads raw `manifest.get(field)` | the store test (1 failed) |
| `compare_runs` hands `candidate_dependencies=None` on | `test_compare_runs_hands_the_run_dirs_edges_and_hosts_to_the_diff` (1 failed) |

Reverted from copies; 39 passed after.

**Deviation.** The whole-GiB RAM bucket is Ruslan's call (2026-11-28), no longer pending; `hostinfo.memory_key` rounds to the
nearest GiB, not the floor - a 16 GiB host reports ~15.6, where a floor's boundary sits (the field pair keys 16 and 16). It is the
one place `differing_fields`, `describe` and `store_aggregate.host_class` read memory, so "drop memory" stays one line. The median
takes baselines of 1 s or more and needs 5 of them; below, `median_ratio` is null, rows rank by raw change and the text says why.
An empty or missing side makes `edge_diff` null; which side is `ComparisonResult.edge_diff_unread`, text-only, not published. The
text ranks by |residual| as rows rank by |delta|, so perl -48 s is fourth where the Decision read "+27 s" signed; JSON keeps
`ranked_by: absolute-duration-delta`. The confidence caveat left with the warning (`low_confidence` untouched). `host_class` labels
`16 GiB`, not bytes, and reads a `host/v1` `memory_mb`. Undeclared surfaces: `docs/guides/json-contracts.md` (646 -> 652 keys),
`tests/unit/test_the_loop_stays_fast.py` `CEILING` p90 71 -> 72, `tests/unit/test_the_store_speaks_for_more_than_one_build.py`.
