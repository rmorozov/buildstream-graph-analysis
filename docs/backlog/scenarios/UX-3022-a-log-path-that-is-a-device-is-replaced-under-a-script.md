# UX-3022: a `--wrapped-log` that is a FIFO or a device is replaced under a script

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 272's breaker, 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none yet - `tests/unit/test_a_capture_reports_its_own_build.py` holds a FIFO that the script makes itself

## Motivation

`bga capture run --wrapped-log PATH -- ./script.sh`, PATH a FIFO or a character device (1,3): each was gone after the capture and a regular
file stood there, on main too. `run_wrapper_command` removes what is at the path so that its shim can make the log anew. As root,
`/dev/null` itself would go (read, not run). A directory there ends the capture in a traceback, after the earlier books went.

## Decomposition

surfaces: `run_wrapper_command` in `tools/bst_run_wrapped.py`, the open of the outputs in `tools/bst_native_build_tracer.py`
inputs: a FIFO, a device, a directory, a link to each; `bga capture run` and `python -m tools.bst_run_wrapped`
gap: the removal does not ask what stands there

## Required Fix

Nothing but a regular file is removed. What a script's capture does with such a path instead, refuse it or log elsewhere, is the Decision.

## Out of Scope

A direct `bst build`, which writes to a FIFO in place.

## Acceptance Test

A FIFO at `--wrapped-log` under a script is still a FIFO afterwards; a mutation that removes it reddens it (container).
