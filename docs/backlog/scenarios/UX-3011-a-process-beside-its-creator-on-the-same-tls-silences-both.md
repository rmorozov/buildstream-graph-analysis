# UX-3011: a process that runs beside its creator on the same TLS silences both

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 274's breaker, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

**Invariant:** a path the program opened is in the log, or the log says a block or a path was lost.

## Motivation

A raw `clone(CLONE_VM | SIGCHLD)` from the main thread shares its thread-local storage, so `g_in_hook` too: whoever opens while the
other is in the hook is skipped. Both sides opening files, 5 runs of 4,000 opens: 3,372 of 20,000 paths gone, 9,531 before `UX-3003`, unsaid.
With TLS of its own (`CLONE_SETTLS`) such a child loses none.

## Decomposition

surfaces: `open`, `openat` in `tools/native_trace/hook.c`
inputs: a CLONE_VM child without CLONE_SETTLS, beside its creator
gap: a path is lost and nothing says so

## Required Fix

Both sides are recorded, or the log counts what was skipped.

## Out of Scope

A vfork child: its creator is stopped.

## Acceptance Test

The clone case loses no path that the log does not count.
