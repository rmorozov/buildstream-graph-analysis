# UX-2682: a disk that fills during a real build still costs the whole report

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1827` | **Found by:** round 251's real builds, 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_failed_copy_ends_no_other_copy.py`

## Motivation

`UX-1827` was tried on a disk that filled after the build. During a build of 300 elements the first write refused is the
build log's own: `run_wrapped` stops the build and raises, `BookRefused` never comes, and the capture ends in a traceback
with the trace on disk and no report. With the raw log's target on the same disk there is no room for its second copy
either, and the report is not tried although removing the scratch has just freed two thirds of that disk.

## Decomposition

surfaces: `run_wrapped`, `_Log` in `tools/bst_run_wrapped.py`; `run_traced_build`, `main` in `tools/bst_native_build_tracer.py`;
`shortfall` in `bga/plane2.py`
inputs: the log refused mid build, at its last line, at its open; the raw log refused with the trace kept, with none kept
gap: two refusals that end the capture with the trace whole
track: judgement

## Decision

- A refused build log is one more lost record. The build is stopped, as before: the hook's own writes are refused by the
  same disk, so what it would go on to do is not captured. The log is a prefix; the run extracted from it is marked
  unfinished, so it is no later run's baseline, and its cache keys are not counted.
- A raw log with no room for its copy is read where it was kept.
- Rejected: going on with the build and no log. The report would describe hours of build with no record of them.

`Proof:` on a 20 MB and a 30 MB tmpfs, real BuildStream 2.8.2, the capture ends with its report and exits non-zero.

## Required Fix

Either refusal leaves a report of what had run, which names what was lost.

## Out of Scope

A capture killed by SIGKILL: its trace stays in `.bga/tmp` and `bga capture report` reads it.

## Acceptance Test

A log refused by the kernel (`RLIMIT_FSIZE`) mid build and at its last line, and a raw log kept in the scratch: each gives
a report. Mutation: raise as before (red).
