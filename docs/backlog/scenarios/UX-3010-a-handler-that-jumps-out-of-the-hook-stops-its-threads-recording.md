# UX-3010: a handler that jumps out of the hook stops its thread's recording

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 274's breaker, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

**Invariant:** a path the program opened is in the log, or the log says a block or a path was lost.

## Motivation

A signal handler that `siglongjmp`s while the hook is at work leaves `g_in_hook` set, and that thread records nothing more; since
`UX-3003` it can keep the window's lock too, which costs a block an open. A 300 us `ITIMER_REAL` whose handler jumps, 15,100 opens,
4 runs: 52,410 of 60,400 paths gone, 57,448 before `UX-3003`, all with `dropped=0`. `UX-1786` has the same flag with a killed child.

A SIGSYS handler entered from the hook's own `writev`, under a filter that traps it, also runs with every other signal held
(`UX-3002`): one that execs hands the mask on, `SigBlk fffffffffffbfa27`, and one that jumps keeps it.

## Decomposition

surfaces: `open`, `record_path` in `tools/native_trace/hook.c`
inputs: a handler that jumps while the flag is set, and while the lock is held
gap: a path is lost and nothing says so

## Required Fix

The thread goes on recording, or the log says it stopped, and it keeps its own signal mask.

## Out of Scope

A handler that never returns nor jumps.

## Acceptance Test

The timer case loses no path that the log does not count.
