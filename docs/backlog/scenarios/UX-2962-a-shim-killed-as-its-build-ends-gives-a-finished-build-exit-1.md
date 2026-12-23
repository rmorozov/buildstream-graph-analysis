# UX-2962: a shim killed as its build ends gives a finished build exit 1

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 269's design pass, 2026-12-23 | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_run_wrapped.py` · ordering

**Guard:** none — open; `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py` is where it goes

## Motivation

`UX-2683` ends a build whose recording shim is gone, and exits 1. The shim says "over" once its `run_wrapped` has returned. A SIGKILL
after `bst` ended and before that byte (its last log lines and its own sweep, up to 2 s when a job ignores SIGTERM) finds a build that
finished: the capture says it was stopped and exits 1. On main the exit is the script's. No healthy build is ended.

## Decomposition

surfaces: `_record_build`, `_Recorder.settled` in `tools/bst_run_wrapped.py`
inputs: the shim killed before and after the log's `Return code:` line, with and without a job left
gap: the byte says when the shim is done, not when `bst` is

## Required Fix

A shim killed once its `bst` had ended leaves the capture the script's exit, and what that `bst` left is still ended.

## Out of Scope

A log cut short by the same kill.

## Acceptance Test

A shim killed in its sweep, after `bst` completed, under a script that exits 0: the capture exits 0 with nothing left. A mutation that
drops the new word reddens it (container).
