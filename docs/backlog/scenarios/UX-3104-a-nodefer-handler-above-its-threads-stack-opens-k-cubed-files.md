# UX-3104: an SA_NODEFER handler above its thread's stack opens K^3 files

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 280's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/native_trace/hook.c` · scale

**Guard:** none — open; the Acceptance Test names the guard to write

**Invariant:** a path the program opened is in the log, or the log says a block or a path was lost.

## Motivation

A filter traps a call of the hook's, the SIGSYS handler has SA_NODEFER, runs on an alternate stack above its thread's and opens K files.
Each open there asks for a block and traps again, two levels deep below the block and three above it: K=30 makes 1,419,390 opens, 390 on
main, 25,230 with that stack below. K=150 takes over 30 s.

## Decision

None yet. Round 286 counted a block above the found one as one deeper, which bounds this at K^2 (302 entries for K=150), and took it back: a jump
to a shallower frame looks the same, and every deeper block after it was refused (`UX-3100`, Attack 31; main loses none of those 2,000).

## Decomposition

surfaces: `enter_block` in `tools/native_trace/hook.c`
inputs: an alternate stack above and below; K files a trap
gap: an instrument multiplies the work it watches

## Required Fix

A nested trap costs its handler no more than main does.

## Out of Scope

A handler without SA_NODEFER.

## Acceptance Test

K=150 ends within twice the time it takes with that stack below, and two jumps, the second from a shallower frame, lose no path.
