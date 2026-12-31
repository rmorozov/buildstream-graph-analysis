# UX-4560: a pull that found nothing and took longer than the build is put after the dependencies

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-4468 | **Found by:** the attack on round 366's design, 2026-12-30 | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · wrong-figure

**Guard:** none — open, no guard named yet

## Motivation

`compute_element_stage_durations` in `bga/graph/edg.py` takes an element's longest task as the work that follows its dependencies. A pull asks the cache at once, waits for no element, and may find nothing. Where it took longer than the build that came after, the pull's time is put behind the dependencies and the path can be longer than the time tasks ran:

```text
random captures of one build, the path against the time tasks ran (round 366)
longer than it    97 of 8,994, each with a missed pull longer than its build
before round 366  822 of 9,228, by this and by the cached elements of UX-4468
```

No element of round 360's six builds or of the committed fixtures has both a pull and a build, so how often a real build meets it is not known.

Medium by the group's rule, not by its own harm: `report` · wrong-figure is seen a second time here (`UX-3777`).

`bga whatif --drop-edge` has the same cause behind it: the edges of an element are held by its missed pull too, so a drop saves too little there, 15 of 21,526 dropped edges.

## Decomposition

surfaces: `compute_element_stage_durations`, `compute_element_durations`, and the readers of both
inputs: a pull that found nothing, one that brought the artifact, a fetch, a build tried twice
track: judgement

## Required Fix

Of an element that was built, a pull is time before its build and beside its dependencies, as the fetch is.

## Out of Scope

An element that was pulled and not built: its pull is its work.

## Acceptance Test

A pull of 60 s that found nothing, a build of 10 s after it, behind a dependency of 60 s: the path is 70 s. Mutation: the longest task taken again.
