# UX-2962: a shim killed as its build ends gives a finished build exit 1

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 269's design pass, 2026-12-23 | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

## Tried in round 285, and taken out

- "ended" written once `bst` had exited: a shim killed while up to a pipe of its last output was unread then gave exit 0 over a cut log,
  where main exits 1 and says so (the steward's breaker, 1000 lines and a slow reader).
- "ended" written once the log was whole: it covers next to nothing. The shim is done within 2 ms of that, also with a job left that
  ignores SIGTERM (fake `bst`, the byte read every 2 ms); the long window is a job that holds the output pipe, and there the log is not known to be whole.

## Decision

```text
Route:     the shim writes `r` once `bst` has exited (asked without the reap), no line is half read and the pipe is empty after that. Killed then,
           what it left is ended and the script's status stands. Killed before, it is a cut build and 1, as now.
Files:     tools/bst_run_wrapped.py, tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py
Mutation:  `r` at the exit alone; `r` read as a cut build; `r` not ended
Class:     product
Invariant: exit 0 only over a log that holds all its `bst` wrote
Proof:     waitid on `bst`, then an empty pipe: nothing it wrote can come later
```

The log still has no `Return code:` line: that is out of scope.

## Attacks

First pass, on `e72b7c8b2`: no failure.

1. Suspect, kept: a child of `bst` that writes less often than every 0.25 s can lose lines written after `bst` ended, when the shim is killed then.
   They are no part of the build's log, and the build is whole.

Second pass, on `95293eb00`: no failure.

2. Suspect, kept: where `bst`'s last output has no newline and a job holds the pipe, nothing is told, and a kill then gives exit 1, as on main.

## Required Fix

A shim killed once its `bst` had ended leaves the capture the script's exit, and what that `bst` left is still ended.

## Out of Scope

A log cut short by the same kill.

## Acceptance Test

A shim killed in its sweep, after `bst` completed, under a script that exits 0: the capture exits 0 with nothing left. A mutation that
drops the new word reddens it (container).

## Outcome (round 304, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

The shim killed with SIGKILL after its `bst` completed, in its sweep, under a script that exits 0 (`c62.py`):

```text
main dd13dd959    exit 1, "the build was stopped"
here              exit 0, what `bst` left is ended
```

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| not told where the pipe's end comes first | `test_the_pipes_end_says_that_all_is_read_too` |
| told with data in the pipe | `test_what_came_as_bst_ended_is_read_first` |
| told in the middle of a line | `test_all_is_read_once_bst_ended_and_the_pipe_is_empty` |
| a cut build taken for a whole one; what it left not ended; the word not written | `test_a_shim_killed_once_its_bst_has_ended_leaves_the_scripts_status` |

### Deviation from the Required Fix

None. The word is `r`, written over `h` once `bst` has ended and its pipe is empty.
