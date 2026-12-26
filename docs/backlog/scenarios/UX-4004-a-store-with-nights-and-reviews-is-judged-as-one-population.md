# UX-4004: the trend and an element's history judge nights and reviews as one population

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 337, reading the store at the owner's daily load ([`UX-3743`](UX-3743-the-store-is-not-read-at-hundreds-of-builds-a-day.md)) | **Serves:** R4, R7 | **Topic:** store | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

The aggregate groups by host and declared build class (`UX-898`, `UX-1285`). Three readers of the same store do not. `_mark_verdicts` judges each run against every
earlier one, `element_history` filters by host only, and the page's band takes every earlier run. Forty builds, nothing changed, each second one a night that takes
twice as long ([`pooled.py`](../../audits/data/round-337/pooled.py)):

```text
the store's verdicts    night: 6 of 20 "regressed"; review: none
history of cmake-stage1 in a review run, s    2068, 996, 2034, 1061, 2174, 1084, 2232, 1126, 2296, 1123, 2292, 1152
```

The page draws those six as regressions, and an element's spread is the distance between two kinds of build.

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
