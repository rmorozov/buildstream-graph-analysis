# UX-1397: an element starved by its siblings is not called compute-bound

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R1, R2, R5 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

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
`starved_sibling_wall_s`, `starved_sibling_lost_s`, `starved_siblings` (`[{element, wall_s}]`, top 3), `starved_unknown`.
Join: `starved` (with `sibling_wall_us`, `sibling_lost_us`, `siblings`) and `siblings` (Plane 1 BUILD overlap, the
unmeasured route only) on the row. Four step ids, each its own grouped heading: `starved-by-siblings`,
`starved-by-outside-load`, `starved-cause-not-attributed`, `contention-not-measured`.

**Deviation from the Decision** (the session's, recorded):

1. `_compute_bound_step` returns a list - serial and starved steps each print, compute-bound only when neither does: after
   UX-1402 cmake-stage1 is off the compute-bound path, so a starved check behind it printed nothing on the field capture.
2. A `starved_unknown` row takes the old report's sibling-overlap route.
3. A group heads measured and unmeasured members apart: unmeasured is its own id, so it never joins a measured group.
4. The reference is not the widest free-core window: the duration-weighted 75th percentile of cores busy over the windows
   with a core idle, and under 30 s of them is `starved_unknown` - one 2 s spike at 3.9 then 998 s at 2.0 read 99.8%.
5. Measured starved time with no sibling overlap is "starved by load outside this build", no siblings named; still refused.

**Review (Codex, #354):** siblings were named from Plane 1 span overlap, so a sibling in second 1 of a 100 s build took the
blame for 60 starved seconds at its end. The tracer now intersects the starved windows with every other traced element's
span; correlate names siblings from that part alone, reads the rest as outside load (parts under 1 ms dropped), and a report
with only the aggregates reads "contention measured, cause not attributed". That case and a 41-71 s half-and-half are guarded.

| mutation (20 cases) | red |
|---|---|
| starved check dropped in `_compute_bound_step` (the Decision's) | 12 failed |
| reference quantile 0.75 -> 1.0; 30 s free floor -> 0 | spike, 1 failed each |
| `cores < reference` -> `<=` / starved `idle <` -> `<=` / free `idle >=` -> `>` | 2 / 1 / 1 failed |
| span clip removed / idle `None` counted starved / tracer never starved | 1 / 1 / 9 failed |
| measured line 15% -> 50% / -> 0 | `[700-300]` / `[900-100]`, 1 failed each |
| overlap line -> 25% / never refuses / any overlap refuses | `[20%]` 1 / 5 / `[5%]` 1 failed |
| `TaskKind.BUILD` filter removed | `[pull-and-fetch]`, 1 failed |
| unmeasured shares the measured id / `_grouped_starved` -> `None` | 5 / 1 failed |
| pre-review rule: Plane 1 overlap names the culprit | reviewer's case, sub-ms (2 failed) |
| whole starved time named after any sibling | 41-71 s case, 1 failed |
| tracer: no other elements / own span as a sibling | 5 / 5 failed |
| tracer: sum not union / no window clip / non-overlapping kept | 1 / 2 / 2 failed |
| tracer: sibling lost = covered wall | 2 failed |
| aggregates attributed anyway / remainder never outside / outside lost = whole | 1 / 3 / 1 failed |
| 1 ms part floor -> 1 µs | sub-ms case, 1 failed |
| tracer near-span prefilter removed | survives: an optimisation, equivalent |

Reverted from copies, files byte-identical; `make lint` clean; touching selection (308 files, `pytest -n 2`): 6343 passed, 0 failed.

**Field reading:** run 46247207410 (783dba2b incremental b4, AMD EPYC 9V45, 4 logical / 2 physical), `captures/fdsdk/783dba2b-incremental-b4j4-46247207410`: cmake-stage1 `starved_wall_s` 22.1, `starved_lost_s` 13.0, `starved_sibling_lost_s` 13.0, siblings openssl 22.1 s, icu 20.1 s, meson 15.3 s; python3 74.1 s starved, 44.7 s lost, all beside git-minimal; doxygen 2.0 s starved, 0 sibling. All under the 2 min line, so `bga correlate` names no starved element on this run; cmake-stage1 built in 19.7 min here against 33.7 min on cold capture A.

**Reviews 2-3 (#354):** the span, a lost exit, a reused pid, an unrecorded sample: each counted a sibling that was not there.
Coverage is three-valued per interval (`_ActiveIntervals`): certain = closed processes, merged; possible = a lost exit (to the reuse
instant when pairing's `end_bound_ts` has one, else the trace's last finish) and every CPU-sampled window; else absent. Starved time
is a sibling's where one is certain, `starved_unattributed_*` where only possible, outside load where all are absent;
`_starved_calibration` subtracts `starved_sibling_lost_s` only. The index is lazy, built once. Cases (A 0-100 s starved 40-90 s, 25 s lost):
B 0-10 + 90-100 s sibling 50 -> 0 s; pid 2 at 5 s reused at 10 s 50 -> 0; B 10-11 + 95-96 s with a sample at 55-66 s outside 50 -> unattributed 11 s;
H4 (B closed 0-10 s, START at 20 s never ended) unattributed 0 -> 50 s; H5 (pid 2 at 5 s reused at 90 s) sibling 50 s, replay-credited -> 0, unattributed 50 s.
250k intervals, `cpu_windows={}`: 63.2 -> 30.6 MiB. Mutations (54 pass; failed tests): lost exit to span end 1, bound certain 3 / ignored 2 /
start only 3 / unpaired 2, exit dropped 5, cache dropped 1, eager index 1, CPU windows dropped 4 / per-element 2, one span 7, end overwritten 1,
prefix max 3, unattributed 8 / gross 6, own element 18, advice step 4 / outside 3, replay outside 3. H8, recorded not fixed: a same-parent pid reuse with a lost END pairs as one closed record (undecidable, UX-133).
**Review 4:** each starved window rescanned every sample in the element's span: 2k/4k/8k disjoint windows 0.23/0.89/3.60 s -> 0.007/0.008/0.016 s, one sweep (`_Runs.beside_each`). Mutations: no pruning 1 (visits 3n), no end filter 11; the sweep matches a full scan on 200 random sets.
