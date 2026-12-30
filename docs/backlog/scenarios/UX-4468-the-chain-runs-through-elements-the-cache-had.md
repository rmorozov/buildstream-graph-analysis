# UX-4468: the critical path runs through cached elements and is longer than the build

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-4460`'s build of six large elements, 2026-12-30 | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_critical_path_waits_for_what_the_build_waited_for.py`

**Raises:** `bga/graph/edg.py`, `bga/floors/cold.py`, `bga/structural/analyzer.py` - each asks for the edges that gate

## Motivation

```text
$ bga analyze, giants-mixed of round 360: 6 elements asked for, their dependencies in the cache
WARNING bga.validation.invariants: Model score reduced: T_C (5982650000) < LB (7348600000)
the critical path is 121.6% of the time tasks were running
components/_private/gcc-base.bst  50.6 min (41.3% of path) -> fixing it saves 50.6 min (50.2% of the build)
components/grpc.bst               71.8 min (58.6% of path) -> fixing it saves 38.6 min
1 h 44 min (103.6% of the build) is what these 3 are worth together
```

`grpc` began 1,085 s into the build and `gcc-base` ended at 3,036 s, so neither waited for the other. The chain joins them through `gcc-libs`, `cmake` and 10 more elements that were in the cache: 0 s each, and as good as built.

It needs an element that is rebuilt while what was made from it is still cached. Here the harness removed the artifacts; a cache that lost one, or got only some, does the same.

## Decomposition

surfaces: the critical path and its floor in `bga/`, over `run/trace.json`'s spans
inputs: a cached element between two that built; a runtime dependency that a sandbox still has to wait for; a build with nothing cached
track: judgement: which edges of a cached element a build waits for

## Decision

```text
Route:     an element is buildable when each build dependency is cached and each of their runtime dependencies is, all the way down
           (`_buildable`, `_update_ready_for_runtime_and_cached` in BuildStream 2.8.2's `element.py`). So a build waits for nothing that a cached
           element was made from. An edge from an element that ran into one that did not build is taken out, and one is put in from each
           element that ran and that a built one needs at run time through cached ones. One function says it, for the path, the floors, the slack, the
           replay, the wait attribution and the Monte-Carlo runs
           a graph that does not say whether an edge is a runtime one too: the clock says whether the build waited
           a pull waits for no element, so its edge goes; pulls that ran one after another stay a chain, for the fetchers' queue made them one
Rejected:  every cached element dropped with its edges: what a build needs at run time through it would be lost, and with it a real wait
           the path cut where two overlap: the clock hides a wait that did not bind, and the path would change with noise
Files:     bga/graph/waits.py (new) bga/graph/edg.py bga/analyzer.py bga/normalize/timestamps.py bga/diagnostics/analyzer.py bga/floors/cold.py
           bga/structural/analyzer.py bga/ingest/models.py
Size:      about 110 lines, 90 of tests
Guard:     the new file, over each input
Mutation:  the edges put back; the runtime needs left out, or one level of them; an unrecorded half taken as waited, and as not; a chain of pulls cut
Class:     product
Invariant: no two neighbours on the path that ran at the same time; the path is never longer than the time tasks ran; with nothing cached no edge moves
```

## Required Fix

The chain has no pair of elements that ran at the same time, and is never longer than the time tasks ran.

## Out of Scope

A build where every cached element has only cached dependencies. Declined: its chain is right today, because no edge crosses.

## Acceptance Test

A cached element between two that overlapped: the path holds one of them. Mutation: the edges of a cached element put back.
