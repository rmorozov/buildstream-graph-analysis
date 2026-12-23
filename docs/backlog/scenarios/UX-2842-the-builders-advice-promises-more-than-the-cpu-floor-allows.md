# UX-2842: the first action promises a saving below the run's own CPU floor

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_capacity_bound_run_is_priced_at_its_builders.py`

## Motivation

Action 1 on run N: 300 generated C++ elements, 4 builders x 4 jobs on 4 cores, cold: remove `notparallel` from
m165.bst, "replays 1.6 min shorter" (`replayed_delta_us` 93350000), from the builders sweep's 295.25 s at 4 to 201.90
s at 6. The same report's certified floor is LB_cpu 4.1 min of the 4.9: the four cores were full, so at most 0.8 min
exists on this host. The replay hands out builders and never asks whether a core is free to run them.

## Decomposition

surfaces: `bga/findings.py`'s first action, the sweep's recommendation line, the page's hero
inputs: a run on its CPU floor, one far above it, one with no CPU measured
journey: the size-the-agent journey; beside `UX-2841`
gap: two certified numbers in one report exclude each other, and the reader acts on the wrong one

## Required Fix

A replayed saving is capped at the build minus LB_cpu when the CPU was measured, and the line names the floor that
capped it. Unmeasured CPU is said.

## Out of Scope

Modelling how much a task slows when cores are shared.

## Acceptance Test

On a planted run on its CPU floor no printed saving takes the build below LB_cpu, and removing the cap reddens it. A
run with idle cores prints what it does today.

## Outcome (round 263, 2026-12-23)

On the same build LB_cpu is 4.1 of the replay's 4.9 min.

```text
replayed_delta_us of the first action   before 93350000 (1.6 min)   after 50530281 (51 s)
its clause                              names the floor when the floor is what stops it
```

| mutation | reddens |
|---|---|
| the clause's cap removed | the row on the floor |
| the saving's cap removed | the row on the floor |
| either caller stops passing the floor | the first action |

Deviation: with no CPU measured the figure and its "(replayed, no contention)" stay as they were; the report's coverage
lines already say that Plane 2 was not read, so no second sentence was added.
