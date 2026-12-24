# UX-3418: The worth of removing `notparallel` ignores a full host

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the repeat outsider walk, 2026-12-24, main 5baf534a9, examples/06 renamed (/mnt/project-files/agent-skills-walk-2026-12-24-repeat/) | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_pins_worth_stops_at_the_cpu_floor.py`

## Motivation

After the edge fix the page said `engine.bst` was worth 7.0 s (40.8% of the build), `it is waiting, not computing ... remove notparallel`, with 3.38 of 4
cores busy. Eight cold builds on an idle host: 16.4, 16.1, 14.9, 15.2 s with it, 16.6, 16.1, 15.1, 16.3 s without: no saving. The report's own
`LB_cpu` is 12.4 s of a 17.2 s build, so 4.8 s was the most any change of width could give.

## Decomposition

surfaces: `_low_cores_step`, `_upper_bound` in `bga/correlate.py`; the same claim in `bga/findings.py`
inputs: a pinned element on a nearly full host, on an idle one, no `host_cpu_count`, no Plane 2
journey: R1 ranks the next fix after the first
gap: a figure the run's own CPU floor rules out

## Required Fix

The pinned step's figure is no more than the build's time above its CPU floor, and on a busy host it says that the other elements already use the cores.

## Decision

Files: bga/correlate.py, bga/findings.py, tests/unit/test_a_pins_worth_stops_at_the_cpu_floor.py
Guard: `tests/unit/test_a_pins_worth_stops_at_the_cpu_floor.py`
Mutation: the cap dropped; the busy-host clause dropped
Model: sonnet, high

- **Route:** the bound is `min(worth, total - LB_cpu)`. Where the run is at or over the share of cores that prints `do NOT raise capacity`, the step adds how many cores were busy and that a wider build shares them.
- The element's own saving stays in `whatif`; only the build's figure is capped.

## Out of Scope

Modelling contention. The ranking order.

## Acceptance Test

On the walk's run the step names at most 4.8 s and the busy cores; on an idle host the text is unchanged; dropping the cap reddens it.
