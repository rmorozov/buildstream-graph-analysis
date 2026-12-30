# UX-1405: the builders replay says when its durations were measured contended

**Priority:** High | **Status:** 🟡 In Progress | **Depends on:** UX-1397, UX-1399 | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R5, R1 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_builders_replay_takes_off_the_wait_for_a_core.py`, `tests/unit/test_the_builders_replay_says_its_durations_were_contended.py`

**Raises:** `bga/cli.py`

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
[lost 40/30, all beside siblings] puts 2 at 80.0 s against 2.2 min at 1 (35.0% of task time measured contended at
    4: 70.0 s starved beside sibling builds, taken off each element below 4 builders); walls 130 / 80 / 90 / 100 s
[a 30 of 40 beside siblings, b aggregates only] against 2.8 min at 1 (35.0% ... at 4: 30.0 s starved beside sibling
    builds, taken off 1 of 2 elements below 4 builders; 10.0 s lost to outside load, not recoverable by builders;
    30.0 s with no cause attributed, replayed unchanged)
[aggregates only] against 3.3 min at 1 (contention measured, cause not attributed: 35.0% of task time at 4, 70.0 s
    starved; the replay holds durations as measured); header "durations held fixed"
[lone 100 s build, 30 s lost, 0 beside siblings] no points; bga sweep --plane2 sweeps[0] 100 s, the fixed caveat
[100/50 s, lost 60/30] No builders count proposed: no step gains 5% - this run's replay puts 4 at 1.7 min against
    60.0 s at 1 (60.0% ...: 1.5 min starved beside sibling builds, taken off each element below 4 builders)
[retried 100+100, 40] builders 1 at 160 s; 20.0% of task time, 40.0 s starved
bga sweep --plane2: 130.00 / 80.00 / 90.00 / 100.00 s, no Calibrated column, no monotonicity violations, and
  Note: Below 4 builders each task starved beside a sibling build (Plane 2) replays its measured duration less ...
```

The guard: 18 passed. Touching selector against `bbcb661d` (226 files) green in five `-n 2` chunks: 635, 674, 804,
813 and 2502 passed. Growth edits (rework 0): `test_the_loop_stays_fast.py`'s ceiling `max` 223 -> 224,
`test_the_builders_line_reads_this_runs_sweep.py`'s `at 1;` now `at 1 (contention`.

**Decision deviations** (the session's, rework 1): a retried element's lost time splits over its BUILD attempts by
duration, counted once, and the points key on the attempt (`capacity_sweep` reads a 4-tuple key first -
`bga/replay/scheduler.py`, `CalibrationKey` widened); a partly measured run names "N of M elements"; `bga sweep`'s
starved path swaps the fixed-duration caveat in text and JSON for the starved note, drops the Calibrated column and the
monotonicity list; a contention-aware sweep with no 5% step still prints its walls and share.

**Review (Codex, #354)**: a lone build starved by outside load was calibrated as if fewer builders removed it. The
points now come from `starved_sibling_lost_s` only (UX-1397's review fields); outside-load lost is named as not
recoverable by builders, and a row with only the old aggregates says "contention measured, cause not attributed" and
replays unchanged. The approaches header reads "less sibling-starved time" only when some was subtracted.

| mutation | red (of 18) |
|---|---|
| N1 points from `starved_lost_s` / N2 aggregates read as all-sibling | 2 / 3 |
| N3 outside load not named / N4 unattributed not named / N9 outside = all starved | 2 / 1 / 5 |
| N5 aggregate-only sentence dropped / N6 header ignores a zero subtraction | 1 / 1 |
| N7 "none of it beside sibling builds" dropped / N8 "each element" on measured, not attributed | 1 / 1 |
| M1 calibration built with lost 0 / M11 low point at 2, not 1 | 9 / 3 |
| M2 `_own_sweep` passes no calibration / M6 the share reads 0 | 8 / 8 |
| M3 `bga sweep` skips the starved points / M3b its `--resource PROCESS` gate dropped | 2 / 1 |
| M4 the unmeasured note returns `''` / M5 the no-report reason falls through | 2 / 1 |
| M7 header always "held fixed" / M7b its builders gate dropped | 1 / 1 |
| M8 retry lost not split / M9 key drops the attempt / M9b `capacity_sweep` ignores it | 2 / 3 / 9 |
| M10 lost not capped at duration / M12 `starved_unknown` filter / M13 non-BUILD calibrated | 1 / 1 / 1 |
| M14 `builders > 1` gate / M15 unmeasured count not named / M24 "the rest" dropped | 1 / 1 / 1 |
| M16 the builders-1 wording dropped / M17 no-5% sweep returns `None` / M18 its line not printed | 1 / 2 / 1 |
| M19 sweep keeps the fixed caveat / M22 text / M23 JSON print it | 2 / 1 / 1 |
| M20 Calibrated column kept / M21 monotonicity list kept | 2 / 2 |

The header's `known` gate (rework 1's M7c) is gone: `lost_us` implies it, and the mutation survived as equivalent.

**Field reading, open:** run 46247207410 (EPYC 9V45) replays builders-1 at 3622.7 s with the correction and 3680.4 s without (`bga sweep RUN --max-capacity 4`), against 1.04 h measured on an EPYC 7763: both inside 15%, the uncorrected one closer, so this pair cannot show the correction helps. Pending: a matched-host builders-1/4 pair, error read with and without the correction (owner review 4731658945). Two more b4 dispatches missed the 7763: 46277614939 landed on a Xeon 6975P-C and 46282998627 on an EPYC 9V45; the runner class is not selectable, so the pair needs a builders-1 run on whichever host a b4 run lands on, or a fixed host.
