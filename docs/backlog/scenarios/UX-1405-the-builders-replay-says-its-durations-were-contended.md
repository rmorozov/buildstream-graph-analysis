# UX-1405: the builders replay says when its durations were measured contended

**Priority:** High | **Status:** 🟡 In Progress | **Depends on:** UX-1397, UX-1399 | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R5, R1 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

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

Round 177, 2026-11-28, on `5bdf26b5`. Field data: `c-dd4b4ece-incremental-b4j4-41294887387` (builders 4) and
`783dba2b-incremental-b1j4-46138924901` (builders 1, 1.04 h measured), each `bga analyze x/run --plane2
x/native-report.json`.

**Gap measured**, before the change, the builders-4 capture:

```text
this run's replay puts 2 at 59.8 min against 1.8 h at 1, its knee at 2; more builders buy 0.5% on the replay, ...
```

**Close measured.** Neither capture's report carries `starved_wall_s` (both predate UX-1397), so the replay is
unchanged and the line says so; the `within 15% of 1.04 h` bar is **not measured** (the raw trace is omitted, so the
fields cannot be re-derived) and needs a fresh builders-4 capture:

```text
b4: puts 2 at 59.8 min against 1.8 h at 1 (contention unmeasured: the Plane 2 report carries no starved time, so it
    assumes durations do not change with builders), its knee at 2; ...
b1: puts 1 at 62.7 min (contention unmeasured: the Plane 2 report carries no starved time, ...), its knee at 2; ...
bga sweep (b4, --plane2, --max-capacity 4): 6317.30 / 3585.95 / 3567.80 / 3567.80 s, the fixed-duration caveat
```

Synthetic runs at builders 4 on 4 cores (`tests/unit/test_the_builders_replay_says_its_durations_were_contended.py`):

```text
[100/100 s, lost 40/30] puts 2 at 80.0 s against 2.2 min at 1 (35.0% of task time measured contended at 4, 70.0 s
                        starved, taken off each element below 4 builders); walls 130 / 80 / 90 / 100 s
[b unknown]             against 2.7 min at 1 (1 of 2 elements measured contended at 4: 20.0% of task time, 40.0 s
                        starved, taken off below 4 builders; the rest replay unchanged)
[100/50 s, lost 60/30]  Builders (ready-set width): 2, from the replay's ready-set width
                          No builders count proposed: no step gains 5% - this run's replay puts 4 at 1.7 min against
                          60.0 s at 1 (60.0% of task time measured contended at 4, 1.5 min starved, ...)
[retried 100+100, 40]   builders 1 at 160 s; 20.0% of task time, 40.0 s starved
[builders 1]            (35.0% ... contended at 1, 70.0 s starved, durations held above 1 builder); header "held fixed"
[no Plane 2]            against 3.3 min at 1 (contention unmeasured: no Plane 2 report, ...)
bga sweep --plane2:     130.00 / 80.00 / 90.00 / 100.00 s, no Calibrated column, no monotonicity violations, and
  Note: Below 4 builders each task with measured starved time (Plane 2) replays its measured duration less that
  starved time - derived from this one capture at 4 builders, not calibrated from captured runs; ...
```

The guard: 15 passed. Touching selector against `5bdf26b5` (228 files) green in five `-n 2` chunks: 635, 639, 804,
797 and 2534 passed. Growth edits: `test_the_loop_stays_fast.py`'s ceiling `max` 223 -> 224 (its own comment-per-growth
convention), `test_the_builders_line_reads_this_runs_sweep.py`'s `at 1;` now `at 1 (contention`.

**Decision deviations** (the session's, rework 1): a retried element's `starved_lost_s` splits over its BUILD attempts
by duration, counted once, and the points key on the attempt (`capacity_sweep` reads a 4-tuple key first -
`bga/replay/scheduler.py`, `CalibrationKey` widened); a partly measured run names "N of M elements"; `bga sweep`'s
starved path swaps the fixed-duration caveat in text and JSON for the starved note, drops the Calibrated column and the
monotonicity list; a contention-aware sweep with no 5% step still prints its walls and share.

| mutation | red (of 15) |
|---|---|
| M1 calibration built with lost 0 / M11 low point at 2, not 1 | 8 / 3 |
| M2 `_own_sweep` passes no calibration | 7 |
| M3 `bga sweep` skips the starved points / M3b its `--resource PROCESS` gate dropped | 2 / 1 |
| M4 the unmeasured note returns `''` / M5 the no-report reason falls through | 2 / 1 |
| M6 the share reads `0 * lost` | 5 |
| M7 header always "held fixed" / M7b its builders gate / M7c its known gate dropped | 1 / 1 / 1 |
| M8 retry lost not split / M9 key drops the attempt / M9b `capacity_sweep` ignores it | 2 / 3 / 8 |
| M10 lost not capped at duration / M12 `starved_unknown` filter / M13 non-BUILD calibrated | 1 / 1 / 1 |
| M14 `builders > 1` gate / M15 mixed says "each element" / M24 "the rest" dropped | 1 / 1 / 1 |
| M16 the builders-1 wording dropped | 1 |
| M17 no-5% sweep returns `None` / M18 its line not printed | 2 / 1 |
| M19 sweep keeps the fixed caveat / M22 text / M23 JSON print it | 2 / 1 / 1 |
| M20 Calibrated column kept / M21 monotonicity list kept | 2 / 2 |

Field reading pending: builders-1 replay within 15% of 1.04 h on a capture with starved fields.
