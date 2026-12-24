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
holds 100.0% of the critical path and fixing it is worth at most 4.7 s (27.6% of the build), but runs at only 0.84
cores busy — ... before touching its sources. No wider build saves more than 4.7 s: the build took 17.2 s and its
measured CPU alone holds 4 cores for 12.4 s; engine.bst taking no time would save 7.0 s. The other elements
already use the cores, 3.38 of 4 busy over this run, so a wider build shares them
```

`bga analyze --plane2`, under RESOURCE WAIT, before and after:

```text
... That is capacity you already have, and unlike `--builders` it cannot contend with itself.
... That is capacity you already have; the other elements already use the cores, so a wider build shares them.
```

Run `20261224T092707Z` (idle host, worth 9.0 s, floor allows it): the step is byte-identical.
`analyze` and `whatif --element engine.bst` still say 7.0 s, the element taking no time.

The capacity-bound run's pin fix (`findings._capacity_fixes`, the hero and table) is held at the same bound, and
dropped where the build already ran at its floor.

**Mutations** (guard: 7 tests):

| mutation | red |
|---|---|
| cap dropped in `correlate._label_upper_bound` | 2 failed, 5 passed |
| busy-host clause dropped | 1 failed, 6 passed |
| cap dropped in `findings._capacity_fixes` | 1 failed, 6 passed |
| busy wording dropped in `_plane2_capacity_hint` | 1 failed, 6 passed |

Not changed: the `Free capacity you already have` lines (finding detail and `report/text.py`) carry no figure and
still print on a full host. `docs/guides/cli.md` says when the pin can contend.
