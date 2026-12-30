# UX-4468: the critical path runs through cached elements and is longer than the build

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-4460`'s build of six large elements, 2026-12-30 | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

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

## Required Fix

The chain has no pair of elements that ran at the same time, and is never longer than the time tasks ran.

## Out of Scope

A build where every cached element has only cached dependencies. Declined: its chain is right today, because no edge crosses.

## Acceptance Test

A cached element between two that overlapped: the path holds one of them. Mutation: the edges of a cached element put back.
