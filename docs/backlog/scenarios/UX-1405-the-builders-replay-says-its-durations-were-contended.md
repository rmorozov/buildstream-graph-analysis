# UX-1405: the builders replay says when its durations were measured contended

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-1397, UX-1399 | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R5, R1 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

On `dd4b4ece-incremental-b4j4-41294887387` (EPYC 7763, builders 4, 0.99 h), the builders line replays builders 1 at 1.8 h. Measured
at builders 1 on the same host class (`783dba2b-incremental-b1j4-46138924901`): 1.04 h. The replay is 73% high because it replays
contended durations serially; four builders buy 5%, not the 45% the replay implies.

## Decomposition

Surfaces: `bga/cli.py` `_builder_pool_recommendation`, `bga sweep`. Depends on UX-1397's starved time per element.

## Required Fix

Where starved time is known, the replay at fewer builders uses each element's duration less its starved time, and the line says how
much of the run's task time was contended; without Plane 2 it says the replay assumes uncontended durations.

## Out of Scope

Modelling contention at more builders than measured.

## Acceptance Test

On the builders-4 capture above with its native report, the builders-1 replay reads within 15% of 1.04 h; a synthetic guard and a
mutation that ignores starved time reddens it.

## Decision

```text
Route:     `_own_sweep` passes UX-14's `contention_calibration` to `capacity_sweep`: per build task with
           `starved_lost_s`, points (measured builders, dur) and (1, dur - lost); the sweep interpolates and never
           extrapolates past the measured count; the line names sum(lost)/sum(task time) as the contended share, and
           without starved fields says the replay assumes durations do not change with builders; `bga sweep` without
           --calibration-dir uses the same points
Deviation: subtract lost seconds, not starved wall - a starved window still ran at ~2.7 of 3.5 cores
           (2018 x (1 - 2.73/3.47) = 430 s lost: 1588 s against 1533 s alone)
Rejected:  a new `duration_overrides` path - copies the calibration's interpolation; one run-wide cores ratio - a proxy
Files:     bga/cli.py (`_builder_pool_recommendation` 497-560, `_own_sweep` 566-578, `_replay_reading` 906-914,
           `cmd_sweep` 1000-1035); tests/unit/test_the_builders_replay_says_its_durations_were_contended.py
Guard:     that file - a 2-element run at builders 4 with `starved_lost_s`: the builders-1 replay is sum(dur - lost),
           the line names the contended share; without Plane 2 it says it assumes the durations hold
Mutation:  build the calibration with lost_us = 0 - the builders-1 wall returns to the contended sum
Class:     product
Split:     one track, after UX-1397 and UX-1399
Question:  decided by the session: the 15% bar needs the siblings attributed, so UX-1399 joins Depends on and the field
           bar is read on a fresh capture with both landed
```

## Outcome
