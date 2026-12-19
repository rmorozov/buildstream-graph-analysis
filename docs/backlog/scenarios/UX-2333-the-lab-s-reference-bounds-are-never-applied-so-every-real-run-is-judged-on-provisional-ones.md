# UX-2333: the lab's reference bounds are never applied, so every real run is judged on provisional ones

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** lane L's real-bst runs, 2026-12-19: 5 of 13 normal runs refused on lateness or drift (N 4 off: lateness p99 130.5 ms, max 140.5 ms against 10 and 100); round 230's sweep, 22 of 54 runs refused | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`lab.BOUNDS` is marked provisional "until three reference repeats set 2 x the largest p99", and `reference_bounds()`
exists, but nothing calls it: every run on real bst is judged on the provisional numbers. On this 4-core container
the meter's own tick lateness reads 16-190 ms at N 4 and 13 on a quiet host (load 0.5-0.8), so whether a run is
judged at all depends on a bound nobody measured.

Round 230's sweep (6 families, seed 1, N 4/13/32, off/auto/patched, `sweep/*/lab.json`): 21 passed, 11 unjudged
(C3 only, UX-2335), 22 refused, 0 failed. The refusals: 12 lateness (9 of them at N 4), 9 `sensor_drift`, 1 host not
quiet. Every drift refusal read 0.933-0.949 against `drift_share` 0.95, one to four misses in 15-78 compared rows,
while passing pool runs read 0.955-1.0: the bound sits inside the spread. Every `off` run compared 0 rows and read 1.0
`pass`, a verdict on nothing.

## Decomposition

surfaces: `tools/vcpu/lab.py` (`main`, a `--reference R` that runs R repeats first and judges the rest on their bounds)
guards: a plan with `--reference 3` judges its runs on `reference_bounds` of the three, and lab.json names the bounds it used
gap: the measured-bounds path is written and never wired
track: judgement

## Required Fix

Wire `reference_bounds`: `--reference R` runs R off-arm repeats at the plan's smallest N, takes 2 x the largest p99 per
timing check, writes the bounds into lab.json, and judges every later run on them; `lateness_max_ms` joins the list.
`drift_share` needs a pool-arm reference (an `off` run has no control rows), and a drift check that compared no
rows reads `n/a`, never `pass`.

## Out of Scope

Moving the meter off the build's CPUs; the C4 per-element overhead (PER_ELEMENT_S).

## Acceptance Test

With `--reference 3`, lab.json carries `bounds` from the three repeats and each later run's harness reads them;
with the call removed, the provisional bounds come back and the guard reds.
