# UX-2333: the lab's reference bounds are never applied, so every real run is judged on provisional ones

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** lane L's real-bst runs, 2026-12-19: 5 of 13 normal runs refused on lateness or drift (N 4 off: lateness p99 130.5 ms, max 140.5 ms against 10 and 100) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`lab.BOUNDS` is marked provisional "until three reference repeats set 2 x the largest p99", and `reference_bounds()`
exists, but nothing calls it: every run on real bst is judged on the provisional numbers. On this 4-core container
the meter's own tick lateness reads 16-190 ms at N 4 and 13 on a quiet host (load 0.5-0.8), so whether a run is
judged at all depends on a bound nobody measured.

## Decomposition

surfaces: `tools/vcpu/lab.py` (`main`, a `--reference R` that runs R repeats first and judges the rest on their bounds)
guards: a plan with `--reference 3` judges its runs on `reference_bounds` of the three, and lab.json names the bounds it used
gap: the measured-bounds path is written and never wired
track: judgement

## Required Fix

Wire `reference_bounds`: `--reference R` runs R off-arm repeats at the plan's smallest N, takes 2 x the largest p99 per
timing check, writes the bounds into lab.json, and judges every later run on them; `lateness_max_ms` joins the list.

## Out of Scope

Moving the meter off the build's CPUs; the C4 per-element overhead (PER_ELEMENT_S).

## Acceptance Test

With `--reference 3`, lab.json carries `bounds` from the three repeats and each later run's harness reads them;
with the call removed, the provisional bounds come back and the guard reds.
