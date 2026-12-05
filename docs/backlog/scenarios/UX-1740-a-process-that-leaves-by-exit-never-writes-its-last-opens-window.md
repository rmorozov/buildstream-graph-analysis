# UX-1740: a process that leaves by `_exit` never writes its last opens window

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's deep breaker on PR 380 (`c68602f59`), 2026-12-04 (`/mnt/project-files/steward-breaker-2026-12-04/brk380/REPORT.md`), item 3 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`hook.c` writes a process's opens window in its destructor, at an exec, or when the window fills. `_exit` runs no
destructor, so the last window is lost. dash leaves its shell, its subshells and its `$(...)` children by
`_exit`. `run.py <hook> dash -c 'read a < r1; ( read b < r2; read c < r3; exit 0 ); x=$(cat r1 < r2); read d < r1'`
makes 6 relative opens: `02686548f` records 1, `c68602f59` (`UX-1613`) 3, and dash has START 2, END 1.

## Decomposition

surfaces: `tools/native_trace/hook.c` (the window's writers)
guards: none
gap: opens made before an `_exit` are never written
track: judgement (interpose `_exit`/`_Exit`, or write the window at a cheaper point than exit)

## Required Fix

A process that leaves by `_exit` or `_Exit` writes its pending window first, as an exec does (`UX-1550`), never
in a vfork child, whose window is its parent's.

## Out of Scope

A process killed by a signal; the missing END for a process that leaves by `_exit`.

## Acceptance Test

The dash recipe above reads relative 6. A vfork child that `_exit`s writes nothing of its parent's window.
Mutation: the `_exit` wrapper's write removed (red).
