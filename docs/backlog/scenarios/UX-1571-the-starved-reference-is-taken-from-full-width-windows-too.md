# UX-1571: the starved reference is taken from an element's full-width windows, not only from windows the host left a core idle in

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R1, R2, R5 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`uncontended_cores` is the 75th percentile of cores busy over windows with >= 1 host core idle (`_starved_fields`, `SERIAL_IDLE_CORES`). On a 4-logical host a full-width element leaves no core idle, so its full-width windows are excluded by construction and the reference is its configure/install/strip width. On `captures/fdsdk/615ab47f-cold-b4j4-46757126385` (D: 126 elements, Xeon 8573C 4/2 cores): doxygen mean 3.49 cores / reference 1.00; gcc-base 3.29 / 1.47; gcc-stage1 3.12 / 1.01; cmake-stage1 2.59 / 1.00, starved 34 s, while it overlapped openssl 17.8, icu 11.6, sqlite 5.1 min and lost ~7.7 min by hand (84 CPU-min at its builders-1 width 3.47, round 3). On `captures/fdsdk/5ec57a69-incremental-b4j4-47211049173` (L: target spirv-llvm-translator, cut llvm, EPYC 9V74 4/2 cores): llvm, alone for 2.3 h, mean 3.81 / reference 1.09.

Write-up: project folder `outsider-walk-2026-12-04/outsider-walk-round4.md`.

## Decomposition

Surface: `tools/bst_native_build_tracer.py` `_starved_fields`. Input classes: element alone at full width; full width beside a sibling; narrow phases only; no sibling-free window.

## Required Fix

The reference is taken from windows where no other element is certainly active (UX-1397's `_ActiveIntervals`), whatever the host idle; with under 30 s of those it is `starved_unknown`. Host idle keeps deciding which windows are starved.

## Out of Scope

Per-phase references; the 1.25-core serial line.

## Acceptance Test

On D, cmake-stage1 reads >= 5 min lost to siblings; on L, llvm's reference reads >= 3.5 cores and 0 starved. A synthetic element at 4.0 cores alone then 2.0 beside a sibling reads starved; a mutation back to host-idle selection reddens it.

## Decision

```text
Route:     reference = duration-weighted q75 of cores busy over the parts of each window where every other element is
           certainly absent (in neither `_ActiveIntervals.certain` nor `.maybe`), whatever the host idle; < 30 s of
           that is `starved_unknown`; a window is starved when `cores < reference` and `idle < reference - cores`
Rejected:  reference from `certain` alone (a lost exit is exactly the contention that biased it); starved test kept at
           `idle < SERIAL_IDLE_CORES` (L reads starved with no sibling); re-deriving from native-report.json (no windows)
Files:     tools/bst_native_build_tracer.py (`_starved_fields` ~5759, index built whenever samples exist);
           bga/correlate.py (`_starved_summary` ~1013); bga/schemas.py (~1461-1481);
           tests/unit/test_an_element_starved_by_its_siblings_is_not_called_compute_bound.py (retire the middle clause
           of `test_the_sibling_index_is_built_only_for_a_report_with_starved_windows`)
Guard:     that file - 4.0 alone then 2.0 beside a sibling reads starved, reference >= 3.9; 3.5 alone at 0.5 idle reads
           0 starved, reference >= 3.5; < 30 s sibling-free reads `starved_unknown`
Mutation:  reference windows selected by `idle >= SERIAL_IDLE_CORES` - case 1 reds; starved test `idle < SERIAL_IDLE_CORES` - case 2 reds
Class:     product
Invariant: none - computed after the shard merge from merged intervals
Split:     track A1 with UX-1577; D and L read only on a re-capture (real-project-capture.yml, L's and D's inputs)
Question:  none; if cmake-stage1's sibling-free time is mostly configure, q75 stays narrow - record it in Outcome
```
