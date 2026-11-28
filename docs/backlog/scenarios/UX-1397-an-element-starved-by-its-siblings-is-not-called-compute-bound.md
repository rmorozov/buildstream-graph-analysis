# UX-1397: an element starved by its siblings is not called compute-bound

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R1, R2, R5 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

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
container: `bga correlate` on `captures/fdsdk/dd4b4ece-incremental-b4j4-41294887387` refuses "compute-bound" for cmake-stage1, naming
openssl (that report has no windows, so no minutes); on `783dba2b-incremental-b1j4-46138924901` it does not; the starved minutes
are read on a fresh builders-4 capture dispatched from the round's branch. A mutation that drops the starved check reddens the guard.

## Decision

```text
Route:     the tracer derives starved time per element from `element_cpu_windows` (t0, t1, cores, host idle) in
           `_starved_fields` beside `_serial_fields`: `uncontended_cores` (widest window with >= 1 idle host core),
           `starved_wall_s` (windows at idle < 1 below that rate), `starved_lost_s` (sum w*(1 - r/ref)),
           `starved_unknown`; correlate refuses "compute-bound" when starved wall > 15% of span, naming minutes and the
           Plane 1 siblings; on a report without the field it refuses when Plane 1 sibling overlap >= 15% of the span
           ("contention not measured, beside X"). No schema bump (plane2/v3 took UX-1358's fields the same way)
Rejected:  correlate-only from published fields - the windows are not published, `cpu_contended_s` counts only windows
           <= 1.25 cores (cmake 36.4 s of 2016.5); involuntary switches per CPU-s - a proxy with no minutes;
           Plane 1 overlap x mean cores - mean rates stand in for windows, siblings unattributed
Files:     tools/bst_native_build_tracer.py (4605-4700, constants beside SERIAL_IDLE_CORES, `finish` ~4792);
           bga/correlate.py (406-425, 448, `_grouped_line` 722 id `starved-by-siblings`, 855-887, Plane 1 spans);
           bga/disclosure.py 588-600; tests/unit/test_an_element_starved_by_its_siblings_is_not_called_compute_bound.py
Guard:     that file - idle-0 windows below the uncontended rate read starved with siblings named; alone reads as before;
           no samples reads starved-unknown; old report with sibling overlap refuses, without overlap as before
Mutation:  return before the starved check in `_compute_bound_step` - the starved case reads compute-bound
Class:     product
Split:     one track, after UX-1402
Question:  decided by the session: the published dd4b4ece report has no windows, so its field bar is the refusal
           naming openssl; the minutes are read on a fresh capture taken from the round's branch
```

## Outcome
