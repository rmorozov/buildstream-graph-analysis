# UX-3101: two processes on one storage can hang in the loader's lock at their first open

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 280's breaker, 2026-12-23, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

**Invariant:** the hook never changes the exit of the program it watches.

## Motivation

The hook looks up libc's `open` at a program's first call of it, through `dlsym`, which takes the loader's lock. Two processes made by a raw
`clone(CLONE_VM)` without `CLONE_SETTLS` share the thread's identity that lock is owned by, and when both make their first open at once one
waits for ever: 0 of 60 runs bare, 2 on main, 3 here. A child made by `vfork` cannot, for its creator waits.

## Decomposition

surfaces: `resolve`, `bst_trace_start` in `tools/native_trace/hook.c`
inputs: a first open from two processes on one storage at once, of the same name and of two names
gap: an instrument hangs the build it watches

## Required Fix

No lock of the loader's is taken in an open: the four names are looked up before the program runs, or without one.

## Out of Scope

A program whose own calls to `dlsym` race.

## Acceptance Test

Two such processes making their first opens at once end in 1,000 of 1,000 runs.
