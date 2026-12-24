# UX-2962: a shim killed as its build ends gives a finished build exit 1

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 269's design pass, 2026-12-23 | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_run_wrapped.py` · ordering

**Guard:** `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py`

## Motivation

`UX-2683` ends a build whose recording shim is gone, and exits 1. The shim says "over" once its `run_wrapped` has returned. A SIGKILL
after `bst` ended and before that byte (its last log lines and its own sweep, up to 2 s when a job ignores SIGTERM) finds a build that
finished: the capture says it was stopped and exits 1. On main the exit is the script's. No healthy build is ended.

## Decomposition

surfaces: `_record_build`, `_Recorder.settled` in `tools/bst_run_wrapped.py`
inputs: the shim killed before and after the log's `Return code:` line, with and without a job left
gap: the byte says when the shim is done, not when `bst` is

## Decision

```text
Route:     The shim's byte gets a third word, "ended", written once its `bst` was seen to end, also while a job of it holds its output.
           A shim gone after that word leaves the script's exit; what the build left is ended as before.
Rejected:  The log's `Return code:` line: the shim may die before it, and a stopped build has none.
Files:     tools/bst_run_wrapped.py
Size:      20
Guard:     test_a_build_run_through_a_wrapper_script_is_captured.py
Mutation:  the word not written; not written while the output is held; "ended" read as "over", so nothing is swept
Class:     product (R1)
Invariant: `UX-2683`'s, and a build that ended by itself never gives a capture exit 1.
Proof:     "has `bst` ended": the kernel's wait status, read without the reap by its parent, the shim.
```

## Required Fix

A shim killed once its `bst` had ended leaves the capture the script's exit, and what that `bst` left is still ended.

## Out of Scope

A log cut short by the same kill.

## Acceptance Test

A shim killed in its sweep, after `bst` completed, under a script that exits 0: the capture exits 0 with nothing left. A mutation that
drops the new word reddens it (container).

## Outcome (round 285, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

The fake `bst` ends by itself, a job of it holds its output, and the shim is then killed; the script exits 0:

```text
main   exit 1, "was gone before the build it recorded had ended"
here   exit 0, the job ended and named
```

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| the word not written; not while the output is held | `test_a_shim_killed_once_its_bst_had_ended_costs_no_exit` |
| read as a build that runs | `test_a_job_that_keeps_a_left_builds_output_is_not_waited_for` |

**Deviation:** none.
