# UX-3418: The worth of removing `notparallel` ignores a full host

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** the repeat outsider walk, 2026-12-24, main 5baf534a9, examples/06 renamed (/mnt/project-files/agent-skills-walk-2026-12-24-repeat/) | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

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

## Outcome

Fixture: the walk's run `20261224T092944Z` (after the edge fix), 17.2 s on 4 cores; `bga correlate <run>`.

**The gap measured** (engine.bst's step, before):

```text
holds 100.0% of the critical path and fixing it is worth 7.0 s (40.8% of the build), but runs at only 0.84 cores
busy — ... remove `notparallel` / raise its job count before touching its sources. That worth is an upper bound,
engine.bst taking no time: engine.bst would still take at least 2.7 s (10.9 s of measured CPU over the host's 4
cores), against 14.0 s now
```

**The close measured** (after):

```text
holds 100.0% of the critical path and fixing it is worth at most 4.8 s (28.0% of the build), but runs at only 0.84
cores busy — ... before touching its sources. No wider build saves more than 4.8 s: the build took 17.2 s and its
measured CPU alone holds 4 cores for 12.4 s; engine.bst taking no time would save 7.0 s. The other elements
already use the cores, 3.38 of 4 busy over this run, so a wider build shares them
```

The cap is the build less the floor, printed in a unit where the three figures subtract: Codex found that 5,470 s and
5,435 s both print `1 h 31 min`, and the 35 s between them read as a full build. A floor that fills the build
(`-j1` step, the RESOURCE WAIT hint, the capacity card's step and pin fix):

```text
holds 100.0% of the critical path, but runs at only 0.84 cores busy — it is waiting, not computing, and its
native build asked for -j1. But the measured CPU already fills the cores, so a wider build is not expected to
shorten this build
```

A `cpu_budget` under the cores the run used (3.38 over 3) was not enforced: the host's cores govern the cap. On a
full host the finding detail, the page and `sweep` no longer call the pin free:

```text
engine.bst asked its native build for -j1; the other elements already use the cores, so a wider build shares them.
```

Run `20261224T092707Z` (idle host): the step is byte-identical. `analyze` and `whatif --element engine.bst` still
say 7.0 s, the element taking no time.

**Mutations** (guard: 17 tests):

| mutation | red |
|---|---|
| cap dropped in `correlate._label_upper_bound` | 2 failed |
| busy-host clause dropped | 1 failed |
| cap dropped in `findings._capacity_fixes` | 1 failed |
| the at-floor branch dropped / its `notparallel` text kept | 3 failed each |
| an unenforced budget kept | 1 failed |
| the cap taken from the rounded figures | 1 failed |
| the unit not held near the room / not checked to subtract | 2 failed / 1 failed |
| the pin called free in the card's detail | 2 failed |
| the card steps to `notparallel` at the floor | 1 failed |
| the hint's floor branch dropped | 1 failed |
| the pin called free in `sweep` | 1 failed |
| a step that prices the path given the build's sentence | 1 failed |

**Residual:** `analyze`'s `LB_cpu` line still divides by an unenforced budget (published, not changed here).

On the joined tree the card's detail ("a wider build shares them") read against its step ("remove `notparallel`"): the
detail now says that it gains less than on free cores.
