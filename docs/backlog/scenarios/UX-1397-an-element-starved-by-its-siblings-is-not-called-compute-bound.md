# UX-1397: an element starved by its siblings is not called compute-bound

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R1, R2, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

fdsdk `783dba2b`, `--builders 4 --max-jobs 4`, 2 physical cores: cmake-stage1 takes 33.7 min beside openssl, icu and sqlite, and
25.6 min alone (`captures/fdsdk/783dba2b-incremental-b1j4-46138924901`), at the same CPU (95 vs 88.7 min). Cores busy 2.60 against
3.47 alone; involuntary switches per CPU-second 720 against 292. `bga correlate` says "already compute-bound at 2.60 cores busy …
shortening it means less work". The tracer samples host idle per window (`cpu_contended_s`, `_sampled_serial`) and uses it only to
exclude windows from the serial stretch.

## Decomposition

Input classes: element alone; element beside siblings on a saturated host; beside siblings on an idle-rich host; no CPU samples.
Surfaces: `tools/bst_native_build_tracer.py` (per-element starved seconds from the sampled windows), `bga/correlate.py` (the line,
the refusal of "compute-bound"), `bga/schemas.py`. Plane 1 overlap names the siblings; no Plane 2 attribution of siblings needed.

## Required Fix

Per element, **starved time**: sampled wall at host idle under one core while the element runs below its own widest uncontended
window rate, and the Plane 1 elements overlapping it. "Already compute-bound" is refused while starved time is over 15% of the span;
the line names the minutes and the siblings instead.

## Out of Scope

Changing BuildStream's scheduling; replay with uncontended durations (UX-1405); attribution of the siblings (UX-1399).

## Acceptance Test

A synthetic native report where one element's windows show host idle 0 and its rate below its uncontended windows reads as starved,
naming its overlapping Plane 1 siblings, with no "compute-bound" line; an element alone reads as before. Field reading, in this
container: `bga correlate` on `captures/fdsdk/dd4b4ece-incremental-b4j4-41294887387` names cmake-stage1 starved, beside openssl;
on `783dba2b-incremental-b1j4-46138924901` it does not. A mutation that drops the starved check reddens the guard.

## Outcome
