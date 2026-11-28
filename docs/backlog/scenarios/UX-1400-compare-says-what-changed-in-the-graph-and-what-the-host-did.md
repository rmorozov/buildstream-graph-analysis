# UX-1400: `compare` says what changed in the graph and what the host did

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R4, R8 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open, no guard named yet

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
           keys on cpu_model, cpu_count and memory floored to whole GiB (Ruslan's call pending; GiB bucket is the
           session's reversible default); physical_cores recorded, not keyed
Measured:  run/graph.json carries 699 declared edges; A vs C: removed openssl->cmake-stage1, added
           python3-packaging->python3-wheel, retyped runtime-minimal->python3-wheel; median 1.0846 (n=105); residuals
           openssl +621 s, cmake-stage1 +500 s, icu +355 s, next +27 s; both hosts floor to 15 GiB
Rejected:  physical_cores in the key (absent on 0.5.0 captures - absent-is-different makes this pair cross-host);
           graph-declared.json (outside the run dir); mean ratio (outliers pull it)
Files:     bga/compare.py, bga/report/text.py, bga/schemas.py (compare/v2 additive), bga/hostinfo.py, bga/store_aggregate.py,
           docs/design/architecture.md, tests/unit/test_compare_names_the_graph_edit_and_the_host_drift.py
Guard:     that file - a removed edge is named; uniform x1.08 + one x1.9 outlier gives median 1.08 and the outlier ranks
           above a larger raw delta; manifests 6 MB apart are `same`, 16 vs 64 GiB and a cpu_count change `different`
Mutation:  diff candidate edges against themselves; `residual_us = delta_us`; compare raw memory_bytes - each one clause
Class:     product
Split:     track A host (hostinfo, store_aggregate), track B edges+residuals (compare, text, schemas, architecture)
Question:  RAM bucket vs drop - put to Ruslan 2026-11-28; R4: this pair stops being refused under --fail-on-*
```

## Outcome
