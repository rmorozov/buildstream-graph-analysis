# UX-3161: a `--diagnose` record that cannot be written fails the build step

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-2758`'s design, round 281, 2026-12-23, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools/native_trace | **Shape:** bounded | **Reading:** container

**Guard:** none — open; the Acceptance Test names it

## Motivation

Under `--diagnose` the shim copies each sandbox's stderr to a file (`run_teed`). When a write to that file fails, the shim
closes the pipe the sandbox writes to, and the step's next line on stderr fails. A step that prints 19,200 bytes to stderr,
under a file size limit of 8,192 bytes, which stands in for a full disk:

| | exit | stdout | stderr passed on |
|---|---|---|---|
| no `--diagnose` | 0 | `done` | 19,200 bytes |
| `--diagnose` | 1 | nothing | 12,240 bytes |

Where the parent leaves SIGPIPE at its default the step ends with 141 from `UX-2758` on.

## Decomposition

surfaces: `tools/native_trace/bwrap_shim.py`
input classes: the record's file refused at open, at the first write, in mid-run; `buildbox-run`'s own end of stderr closed
gap: a diagnostic fails the build it diagnoses

## Required Fix

`run_teed` in `tools/native_trace/bwrap_shim.py` drops the record at its first refused write and passes stderr on to the end.

## Out of Scope

Saying in the report that a record is cut.

## Acceptance Test

The step above exits 0 under `--diagnose` with all 19,200 bytes passed on, in this container. A mutation that closes the pipe
on a refused write reddens it.
