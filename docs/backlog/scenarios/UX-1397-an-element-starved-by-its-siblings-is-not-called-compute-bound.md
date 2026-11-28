# UX-1397: an element starved by its siblings is not called compute-bound

**Priority:** High | **Status:** 🟡 In Progress | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R1, R2, R5 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_an_element_starved_by_its_siblings_is_not_called_compute_bound.py`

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

**Gap measured** (`bga correlate <x>/run <x>/native-report.json`; the published report has serial fields, no starved fields):

```text
dd4b4ece-incremental-b4j4, committed correlate.txt:
  - holds 56.7% of the critical path ... — already compute-bound at 2.73 cores busy of 4 logical / 2 physical, ...
same capture after UX-1402 (cmake-stage1 has 180.4 s serial, over the 2 min line):
  - ... — 3.0 min of its 33.0 min sampled with a core free (9.1%) ran at or under 1.25 cores busy, over the 2.0 min line, ...
  (no line names a sibling)
```

**Close measured**, same commands:

```text
dd4b4ece b4j4, the line UX-1397 adds under the serial line:
  - holds 56.7% of the critical path and fixing it is worth 14.8 min (24.8% of the build) — contention not measured: the native
    report has no starved time, beside components/openssl.bst, components/icu.bst, components/_private/meson.bst for 19.1 min
    of its 33.7 min (56.5%), so this does not call it compute-bound
783dba2b builders-1 (fdsdk_ref 783dba2b, nproc 4): no diff against UX-1402's output (no starved line)
783dba2b-cold-b4j4: bootstrap/gcc beside binutils, coreutils, bash 12.5 of 43.6 min (28.7%); cmake-stage1 beside openssl,
    icu, sqlite 21.4 of 36.6 min (58.4%)
```

The starved minutes need a report carrying `starved_wall_s` — the fresh builders-4 capture from the round's branch, not
taken by this track. Producer: `_starved_fields` publishes `uncontended_cores`, `starved_wall_s`, `starved_lost_s`,
`starved_unknown` (disclosure C / F). Join: `starved` and `siblings` on the row (schema'd; `siblings` from Plane 1 BUILD
`NormalizedTask`s, absent when nothing overlapped, so a join without tasks is unchanged). Three step ids:
`starved-by-siblings`, `starved-by-outside-load`, `contention-not-measured`, each with its own grouped heading.

**Deviation from the Decision** (the session's, recorded):

1. `_compute_bound_step` returns a list - serial and starved steps each print, compute-bound only when neither does: after
   UX-1402 cmake-stage1 is off the compute-bound path, so a starved check behind it printed nothing on the field capture.
2. A `starved_unknown` row takes the old report's sibling-overlap route.
3. A group heads measured and unmeasured members apart: unmeasured is its own id, so it never joins a measured group.
4. The reference is not the widest free-core window: the duration-weighted 75th percentile of cores busy over the windows
   with a core idle, and under 30 s of them is `starved_unknown` - one 2 s spike at 3.9 then 998 s at 2.0 read 99.8%.
5. Measured starved time with no sibling overlap is "starved by load outside this build", no siblings named; still refused.

| mutation | red |
|---|---|
| `starved = None` in `_compute_bound_step` (the Decision's) | 8 failed, 8 passed |
| reference quantile 0.75 -> 1.0 (the widest) | spike (1 failed, 15 passed) |
| 30 s free floor -> 0 | spike (1 failed, 15 passed) |
| `cores < reference` -> `<=` | alone, spike (2 failed, 14 passed) |
| starved `idle < SERIAL_IDLE_CORES` -> `<=` | `[one-idle-core]` (1 failed, 15 passed) |
| free `idle >= SERIAL_IDLE_CORES` -> `>` | alone (1 failed, 15 passed) |
| span clip removed | outside-the-span (1 failed, 15 passed) |
| idle `None` counted starved | `[idle-unsampled]` (1 failed, 15 passed) |
| tracer `cores < reference` -> `cores < 0` | 5 failed, 11 passed |
| measured line 15% -> 50% | `[700.0-300.0-True]` (1 failed, 15 passed) |
| measured line 15% -> 0 | `[900.0-100.0-False]` (1 failed, 15 passed) |
| overlap line 15% -> 25% | old report `[20%]` (1 failed, 15 passed) |
| overlap route never refuses | 5 failed, 11 passed |
| overlap route refuses on any overlap | old report `[5%]` (1 failed, 15 passed) |
| `TaskKind.BUILD` filter removed | old report `[pull-and-fetch]` (1 failed, 15 passed) |
| no-overlap starved still called siblings | outside-load (1 failed, 15 passed) |
| unmeasured shares the measured id | group and 4 more (5 failed, 11 passed) |
| `_grouped_starved` returns `None` | group (1 failed, 15 passed) |

Reverted from copies; 16 passed after, both files byte-identical. `make lint` clean. Touching selection
(`dev_touching.py --base 51b61407 --list`, 309 files, `pytest -n 2` in three chunks): 6328 passed, 105 skipped, 0 failed.

Field reading pending: starved minutes on a fresh builders-4 capture.
