# UX-2713: the builders sweep breaks ties by element name, so a rename changes the recommended builders

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** lane E's real exports, round 253, 2026-12-22 | **Serves:** R1, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_recommended_builders_ignore_element_names.py`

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

## Outcome

Round 312, 2026-12-25. `UX-2841` (`41783326a`) had fixed this one day after it was filed: both heaps break ties on the order the run started its
tasks. This row adds the guard its Acceptance Test asks for, and no code.

40 generated graphs of 7 elements with tied lengths, 8 renamings each, replayed at 1 to 7 builders: 0 moved. With the heaps keyed by name
again, a search over such graphs found eight whose knee moves. The guard holds one of them, over all 720 renamings of its 6 elements:

```text
ties on start order    recommended_builders {2}
ties on names          recommended_builders {2, 3, 4}
```

| mutation | reddened |
|---|---|
| the position is the name's rank, so both heaps are keyed by name | `test_every_renaming_recommends_the_same_builders`, `len({2, 3, 4})` |
| the ready heap alone is keyed by name | the same |

The finish heap alone, keyed by name, does not redden it: on this shape the order of two equal finishes changes nothing the ready heap does not put right.

**Deviation from the Required Fix:** ties break on start order, not on the `graph.json` position; an export keeps both.
