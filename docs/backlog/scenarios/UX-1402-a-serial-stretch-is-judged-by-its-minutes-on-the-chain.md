# UX-1402: a serial stretch is judged by its minutes on the chain as well as its share

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R2, R1 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open, no guard named yet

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
