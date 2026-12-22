# UX-2552: a capture refused before its build still leaves two files

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2231 | **Found by:** round 242's `UX-2231` track, read on its fixed head | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py`

## Motivation

`UX-2231` removes the run directory when the tracer returns 2 and no build wrote a log. Two refusals never reach that
branch: `--jobserver-auth-override @<unreadable>` raises `SystemExit(2)` out of `take_snapshot` and leaves
`capture-context.txt` and `capture.pid` (measured there); a `TraceError` before the build, no bwrap or a hook that will
not compile, returns 1, keeps the directory and prints the `--diagnose` hint (read, not run).

## Decomposition

surfaces: `tools/bga_snapshot.py`
input classes: `SystemExit(2)` from the tracer; a `TraceError` with no build log; an interrupt before the build, which keeps its directory
guards: both leave no run directory; the interrupt still does
gap: `ls .bga/runs/*` after each, on main

## Required Fix

A refusal that started no build leaves no run directory, whichever way it left the tracer.

## Out of Scope

An interrupt, and any run whose `bst` was launched.

## Acceptance Test

`bga snapshot --jobserver 2 --jobserver-auth-override @/nonexistent -- bst build x.bst` leaves `.bga/runs` empty.
