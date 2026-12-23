# UX-2960: a script that ends before its `bst build &` is a finished capture

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 269, on `UX-2683`'s healthy cells, 2026-12-23, pre-existing | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py` is where it goes

## Motivation

`bga capture run -- s.sh`, where `s.sh` runs `bst build all.bst &` and ends 4 s later: the capture exits 0 at once with a report of
what had run, and nothing says that the build goes on. On BuildStream 2.8.2 that build then ends 0, its later elements in no
report (`leftbg.py`).

## Decomposition

surfaces: `run_wrapper_command`, `_Recorder` in `tools/bst_run_wrapped.py`
inputs: a script that ends while its build loads, builds, or prints its summary
gap: `_Recorder` knows that the shim lives and its build is not over, and the capture does not say it

## Required Fix

The capture waits for the build it records, or says that it left it running and exits non-zero.

## Out of Scope

A second `bst build` of the script, which is not recorded.

## Acceptance Test

A script that ends 1 s into a 4 s fake build in its background: the log has `Return code:`, or the exit is not 0 and stderr names the
build. A mutation that drops the check reddens it (container).
