# UX-1402: a serial stretch is judged by its minutes on the chain as well as its share

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R2, R1 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_serial_stretch_is_judged_by_its_minutes_on_the_chain.py`

## Motivation

On `783dba2b-cold-b4j4-45353008659`, bootstrap/gcc (43.6 min, the longest chain element) has 292 s at ≤1.25 cores, 13.9% of its
sampled span, under the 15% line, so `correlate` prints "nothing to gain from their parallelism"; gcc-stage1/2 at 19.6% get the line.

## Decomposition

Surface: `bga/correlate.py`'s serial-stretch line. Input classes: share over the line; share under it with ≥ 2 min on the chain; under both.

## Required Fix

The serial line also prints for a critical-path element with ≥ 2 min of serial stretch whatever its share, and "nothing to gain from
parallelism" is refused for it.

## Out of Scope

The 1.25-core line; the sampler.

## Acceptance Test

`bga correlate` on the capture above prints bootstrap/gcc's serial stretch (≈4.9 min); a synthetic guard holds the three classes and a
mutation removing the minutes gate reddens it.

## Decision

```text
Route:     `_SERIAL_MINUTES_LINE = 120 s` beside `_SERIAL_SHARE_LINE` (bga/correlate.py:64); in `_compute_bound_step`
           "compute-bound" needs share <= 15% AND serial wall < 2 min, else the serial-stretch line prints naming the
           line crossed; only critical-path steps reach it (call at ~1005), so the chain gate comes free
Rejected:  share line at 10% - still misses a long element at 9% and floods short ones; minutes alone - loses short elements
Files:     bga/correlate.py (64, 855-887); tests/unit/test_a_serial_stretch_is_judged_by_its_minutes_on_the_chain.py
Guard:     that file - share over 15% prints; under 15% with >= 2 min prints and no `already-compute-bound`; under both
           reads compute-bound
Mutation:  delete the `or wall_us >= _SERIAL_MINUTES_LINE` term - class 2 reads compute-bound
Class:     product
Split:     one track, ~20 lines; lands before UX-1397 (both edit `_compute_bound_step`)
Question:  none
```

## Outcome

**Gap measured** (`bga correlate <cap783>/run <cap783>/native-report.json`, `783dba2b-cold-b4j4-45353008659`, before the fix):

```text
components/_private/gcc-base.bst, bootstrap/gcc.bst (2 elements, ...):
  - already compute-bound at 2.5-3.4 cores busy of 4 logical / 2 physical — nothing to gain from their parallelism; ...
components/_private/cmake-stage1.bst:
  - ... — already compute-bound at 2.60 cores busy of 4 logical / 2 physical, so there is nothing to gain ...
native-report: bootstrap/gcc serial_wall_s 292.2 share 0.139 · gcc-base 174.2 / 0.078 · cmake-stage1 210.1 / 0.098
```

The gcc-stage1/2 group printed stage2's line verbatim (6.0 min) and dropped stage1's: `serial-stretch` had no grouped line.

**Close measured**, same command:

```text
  - serial stretch at or under 1.25 cores busy, over the 15.0% or the 2.0 min line: components/_private/gcc-base.bst 2.9 min
    (7.8%) most in `freedesktop-sdk-stripper ...`, bootstrap/gcc.bst 4.9 min (13.9%) most in `x86_64-unknown-linux-gnu-c++ ...`
  - serial stretch ... : bootstrap/build/gcc-stage2.bst 6.0 min (19.6%) ..., bootstrap/build/gcc-stage1.bst 3.7 min (15.5%) ...
cmake-stage1: ... 3.5 min of its 35.9 min sampled with a core free (9.8%) ran at or under 1.25 cores busy, over the 2.0 min line ...
```

`_SERIAL_MINUTES_LINE = 120 * US_PER_S` beside the share line; `_compute_bound_step` reads compute-bound only under both and
names the line(s) crossed. `_grouped_line` dispatches through `_GROUPED_LINES` to `_grouped_serial_stretch`, one figure per
member (the old body is `_grouped_shared_line`, unchanged; a new `if` in it tripped C901 at 11). `findings.py`'s analyze-level
`serial-stretch` finding still counts share > 15% only — not in this row's Files.

| mutation | red |
|---|---|
| delete `or wall_us >= _SERIAL_MINUTES_LINE` | the 292 s and the exactly-120 s tests (2 failed, 4 passed) |
| gate `wall_us >= _SERIAL_MINUTES_LINE` -> `>` | `test_exactly_two_minutes_is_on_the_line_and_prints_it` (1 failed, 5 passed) |
| crossed clause `>=` -> `>` | `test_exactly_two_minutes_is_on_the_line_and_prints_it` (1 failed, 5 passed) |
| `_grouped_serial_stretch` returns `None` | `test_a_group_names_each_members_minutes` (1 failed, 5 passed) |
| `_grouped_line` skips `_GROUPED_LINES` | `test_a_group_names_each_members_minutes` (1 failed, 5 passed) |

Reverted from copies; 6 passed after. Exactly 120 s is on the line (`>=`) and prints it; 119.999999 s reads compute-bound.
`make test-touching`: 78 files, 2959 passed, 10 skipped. `make lint` clean.
