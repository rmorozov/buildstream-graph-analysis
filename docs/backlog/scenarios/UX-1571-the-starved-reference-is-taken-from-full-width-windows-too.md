# UX-1571: the starved reference is taken from an element's full-width windows, not only from windows the host left a core idle in

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R1, R2, R5 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_an_element_starved_by_its_siblings_is_not_called_compute_bound.py`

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

## Outcome

Track A1. D and L carry no per-window samples (`native-report.json` only), so the Acceptance Test's real reading
(cmake-stage1 >= 5 min lost to siblings; llvm reference >= 3.5, 0 starved) waits for the re-capture the Decision
names; the synthetic cases stand in. The Question's cmake-stage1 configure share is unread for the same reason.

**Gap measured** (64db01be's tracer, this commit's three guards):

```text
$ python3 -m pytest -n 0 -q <the three new guards>      (tools/bst_native_build_tracer.py from 64db01be)
full width alone 4.0/0.0 idle, then 2.0 beside a sibling: TypeError '>=' NoneType - reference None (0 s with a core idle)
alone 3.9/0.1 idle and 3.5/0.5 idle (L's llvm):           TypeError '>=' NoneType - reference None
under 30 s sibling-free:                                  '0 s sampled ... ' (host-idle count), not '20 s ...'
3 failed in 0.55s
```

**Close measured**: the reference is the q75 over each window's seconds outside every other element's `certain` and
`maybe` runs; starved was `idle < reference - cores` (review fix (1) replaces it); `others` None reads `starved_unknown`.
Case 1 reads reference 4.0, starved 600 s, 600 s beside the sibling, 300 s lost; case 2 reference 3.9, 0 starved.

```text
$ python3 -m pytest -n 2 -q <374 files dev_touching.py --base 64db01be names>
7946 passed, 110 skipped, 8 warnings in 819.23s
$ python3 perf.py 100 1000      (100 elements x 1,000 2 s windows, the index now built whenever samples exist)
100 elements x 1000 windows: 0.87 s          (D: 88 sampled elements, 20,973 s sampled, ~10k windows)
```

Fixtures moved by the change, each re-read: idle-1.0/1.4 windows short of a 3.5 reference now read starved (the
parametrize is 1.5/2.0/None); an element beside a sibling for its whole span has no reference, so seven fixtures
(here and `test_the_builders_replay_says_its_durations_were_contended.py`) gained sibling-free time; the shard
fixtures' two `starved_unknown` strings and `_SHA_ODD_BEFORE` (every element's one window is every other's `maybe`)
moved by the starved fields alone.

**Mutation table** (guard file; each applied to the tracer, run, restored from a copy; 36 passed after):

| mutation | reddened | count |
|---|---|---|
| reference windows `idle >= SERIAL_IDLE_CORES` | full width alone; alone at 0.5 idle; under 30 s | 3 failed, 33 passed |
| starved test `idle < SERIAL_IDLE_CORES` | alone at 0.5 idle reads 0 starved | 1 failed, 35 passed |
| sibling-free from `certain` alone (the rejected route) | under 30 s: a lost exit's `maybe` time | 1 failed, 35 passed |

**Review fixes** (verifiers at 47851587). (1) An element alone that left cores idle read starved by outside load
(400 s at 3.9 then 300 s at 1.0 beside 2.8 idle: 300 s, base 0): a window is now starved only when other work held
the cores it lacked, `host - idle - cores >= max(0.5, 0.5 x (reference - cores))`; the windows carry the host's
logical cores. `attack1571.py` now reads 0 starved on all three alone cases. (2) A report from before this reference
read "reached with no other element building" over a host-idle reference: the row publishes
`uncontended_reference: "sibling_free"` and correlate words a row without it the old way (D's bootstrap/gcc row is
the guard's fixture). (3) `_Runs.beside_each` restarted at run 0 per element; it now bisects each power-of-two
length class from the earliest window less the class's bound (`perf1571.py`, elements x windows, concurrency):

```text
100 x 1000, 4: 0.50 s (base 0.03)   1200 x 100, 4: 0.68 s (0.10)   2400 x 100, 4: 1.34 s (0.20)   2400 x 100, 16: 3.58 s (0.19)
```

The odd-command digest fixture now gives `layer0/e0.bst` 100 s alone, so its reference (0.5) is computed; re-pinned.

| mutation | reddened | count |
|---|---|---|
| starved test back to `idle < reference - cores` | both alone narrow phases; two boundary cases | 4 failed, 40 passed |
| drop the half-a-core floor | 0.4 core held of a 0.4 gap | 1 failed, 43 passed |
| drop the half-the-gap share | 0.9 core held of a 2.0 gap; 0.5 of 1.5 | 2 failed, 42 passed |
| correlate words every row the new way | D's old row; the aggregates-only row | 2 failed, 42 passed |
| each class's sweep starts at `first`, not `first - reach` | the sweep-vs-scan walk and 7 more | 8 failed, 36 passed |
| each class's sweep starts at run 0 | a late element visits 5,001 runs, bound 40 | 1 failed, 44 passed |
