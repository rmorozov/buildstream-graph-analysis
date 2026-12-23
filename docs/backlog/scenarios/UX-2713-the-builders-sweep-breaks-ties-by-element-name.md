# UX-2713: the builders sweep breaks ties by element name, so a rename changes the recommended builders

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** lane E's real exports, round 253, 2026-12-22 | **Serves:** R1, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`bga/replay/scheduler.py` keeps `(priority, task_key)` and `(finish_time, task_key)` in two heaps, so equal priorities and
equal finishes are ordered by name. On one real capture (six elements, admission on) renaming the elements alone moved
`capacity_recommendation.recommended_builders` from 4 to 3:

```text
the capture                              4
its anonymized export                    3
the capture with the export's times only 4
```

No commutation fixture holds such a tie in its sweep, so `UX-1063`'s guard passes. The far side of a shared bundle can
read another recommendation than its owner.

## Decomposition

surfaces: `bga/replay/scheduler.py`'s two heaps
input classes: tied priorities, tied finishes, a renamed graph
journey: `bundle --anonymize` -> `analyze`
guards: the recommended builders are the same under every renaming

## Required Fix

Ties break on the graph's own order (`graph.json` position), as `UX-1063` did for the other lists.

## Out of Scope

Choosing the better of two tied schedules.

## Acceptance Test

A graph with tied priorities in the sweep recommends the same builders under every renaming; a heap keyed by name reddens it.
