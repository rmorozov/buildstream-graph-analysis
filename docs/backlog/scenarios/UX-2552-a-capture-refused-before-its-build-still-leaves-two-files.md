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

## Decision

```text
Route:     `take_snapshot` removes the directory it made when it is left by an exception that is no interrupt and no build
           began: no `build.log`, or one that ends before `bst` was started, nothing read, and no `bst`
           started by this process or behind a script's log. `main` removes it
           on any status but 0 and an interrupt's under the same condition, and returns that status with no `--diagnose`
           hint. What the flags alone refuse is refused before the directory is made.
Files:     tools/bga_snapshot.py
Size:      15
Guard:     test_a_build_run_through_a_wrapper_script_is_captured.py
Mutation:  drop either removal; remove on an interrupt too
Class:     product (R4)
Invariant: none
```

## Required Fix

A refusal that started no build leaves no run directory, whichever way it left the tracer.

## Out of Scope

An interrupt, and any run whose `bst` was launched.

## Acceptance Test

`bga snapshot --jobserver 2 --jobserver-auth-override @/nonexistent -- bst build x.bst` leaves `.bga/runs` empty.

## Outcome (round 260, 2026-12-23) — 🟢 Done

**Premise:** held (`acc.py`, a fake `bst`).

### The gap and the close, measured

```text
bga snapshot --jobserver 2 --jobserver-auth-override @/nonexistent -- bst build x.bst
main   exit 2; left .bga/runs/20261223T075729Z with capture-context.txt and capture.pid
here   exit 2, the same message; .bga/runs is empty
```

### Mutations verified red and reverted

9: no removal on a raise, removal on an interrupt or on its status, `main` removing for status 2 alone, the flags checked after
the directory is made, and each sign of a build ignored (`began`, a log read, a script's refused log), or one a shim could not open taken for a build.

### Deviation from the Required Fix

None.
