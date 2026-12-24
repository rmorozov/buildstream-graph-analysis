# UX-3104: an SA_NODEFER handler above its thread's stack opens K^3 files

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 280's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/native_trace/hook.c` · scale

**Guard:** none — open; the Acceptance Test names the guard to write

**Invariant:** a path the program opened is in the log, or the log says a block or a path was lost.

## Motivation

A filter traps a call of the hook's, the SIGSYS handler has SA_NODEFER, runs on an alternate stack above its thread's and opens K files.
Each open there asks for a block and traps again, two levels deep below the block and three above it: K=30 makes 1,419,390 opens, 390 on
main, 25,230 with that stack below. K=150 takes over 30 s.

## Decomposition

surfaces: `enter_block` in `tools/native_trace/hook.c`
inputs: an alternate stack above and below; K files a trap
gap: an instrument multiplies the work it watches

## Required Fix

A nested trap costs its handler no more than main does.

## Out of Scope

A handler without SA_NODEFER.

## Acceptance Test

K=150 ends within twice main's time.
