# UX-4004: the trend and an element's history judge nights and reviews as one population

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 337, reading the store at the owner's daily load ([`UX-3743`](UX-3743-the-store-is-not-read-at-hundreds-of-builds-a-day.md)) | **Serves:** R4, R7 | **Topic:** store | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_trend_judges_a_run_by_its_own_kind.py`, `tests/unit/test_part_29_reads_the_store_it_has.py`

**Raises:** `bga/buildclass.py`

## Motivation

The aggregate groups by host and declared build class (`UX-898`, `UX-1285`). Three readers of the same store do not. `_mark_verdicts` judges each run against every
earlier one, `element_history` filters by host only, and the page's band takes every earlier run. Forty builds, nothing changed, each second one a night that takes
twice as long ([`pooled.py`](../../audits/data/round-337/pooled.py)):

```text
the store's verdicts    night: 6 of 20 "regressed"; review: none
history of cmake-stage1 in a review run, s    2068, 996, 2034, 1061, 2174, 1084, 2232, 1126, 2296, 1123, 2292, 1152
```

The page draws those six as regressions, and an element's spread is the distance between two kinds of build.

## Decision

```text
Trend:     `_mark_verdicts` keeps one population for each host and `buildclass.key`, and inside it judges by kind, so that one cold night is no regression
History:   `element_history` filters by `buildclass.same_class`
Page:      its band is UX-4000's walk, which has the class
```

## Decomposition

surfaces: `tools/bga_snapshot.py` (`_mark_verdicts`), `bga/store_aggregate.py` (`element_history`), `tools/bga_view.py` (`history`)
inputs: two classes on one host; one class on two hosts; a store that declares none; one class with too few runs
track: judgement

## Required Fix

A run is judged by, and an element's history drawn from, runs of its own class and host: `buildclass.same_class` and `store_aggregate.host_class`. A store that declares nothing answers as today.

## Out of Scope

Which finished runs count (`UX-4000`).

## Acceptance Test

The store above: no run is called regressed, and the review's history holds only reviews. Mutations: drop the class in each reader.

## Outcome (round 338, 2026-12-27)

**The gap and the close**, `pooled.py` on 40 builds with nothing changed, each second one a night twice as long, cloned from one real BuildStream build; `main` at `0d14e8ad7` and this branch:

```text
main     night: 3 of 20 "regressed", 16 "within_observed_range"     history of lib.bst in a review, s: 35 17 32 16 31 16 30 14 29 15 28 14
branch   night: none, 16 "no_significant_change", 1 "improved"      history of lib.bst in a review, s: 18 19 18 18 17 17 17 16 16 14 15 14
```

The one "improved" is the fourth night, 0.05 s below the shortest of the three before it (72.67 s; 72.71, 74.16, 74.37): a band of three runs is narrow, for one class as for all.

**Mutations** (12 tests of the trend, 12 of Part 29):

```text
trend: the class dropped       5 failed     trend: a run that built nothing counts     1 failed
trend: the host dropped        1 failed     history: the class dropped                 1 failed
trend: the kind dropped        1 failed     the key ignores the variant                1 failed
```

**Deviation:** the filing said that a store which declares no class answers as today. It does, but for the kind: a cold build among incremental ones is no longer called a regression, and a
build that found everything cached is no longer what the next one is judged by. That is `UX-4000`'s rule, and the batch asked for one.
