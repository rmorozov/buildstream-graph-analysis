# UX-3102: processes on one storage refuse each other's opens

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 280's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/native_trace/hook.c` · identity

**Guard:** none — open; the Acceptance Test names the guard to write

**Invariant:** a path the program opened is in the log, or the log says a block or a path was lost.

## Motivation

Three processes made by a raw `clone(CLONE_VM)` on one thread-local storage take one another for a handler inside the hook: 61 to 161 of
6,000 relative paths a run are refused, all in `dropped` (main loses 1,361 to 2,948, unsaid); two lose none. A fork child that opens
only in a trapped call's handler and exits there loses its paths, and with no sandbox table nothing says so: 200 of 200, on main too.

## Decomposition

surfaces: `enter_block`, `read_cwd`, `leave_window` in `tools/native_trace/hook.c`
inputs: three and more sharers, absolute and relative; a child that exits inside a handler, with and without a table
gap: an element is called untrusted for reads that nothing stopped

## Required Fix

A sharer is told from a handler, and a child's count reaches the log.

## Out of Scope

Main's own loss, closed by `UX-3011`.

## Acceptance Test

Three sharers of 2,000 relative opens each lose none in 10 runs; the child without a table is said.
