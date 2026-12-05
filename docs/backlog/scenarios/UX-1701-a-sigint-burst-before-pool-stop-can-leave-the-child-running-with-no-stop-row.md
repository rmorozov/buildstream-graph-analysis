# UX-1701: a SIGINT burst before pool stop can leave the child running with no stop row

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-193 breaker, a suspect (`poolstorm5.py`, `poolchild5.py`, /mnt/project-files/round-193-breaker/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`poolstorm5.py <dir> 200 193` sends 2-60 real SIGINTs to a child spinning in `while True` with a live `Pool`, and
expects `pool.stop()` in the child's `finally`. The breaker read 5 hung of 200, three of them (t50, t140, t158) with
controller `hold` rows until the 20 s kill and no stop at all. Measured the same way on main 02686548 and on round
193's branch, one after the other: 1 hung of 200 each, so the class predates round 193. Reruns under a
`faulthandler` dump at 8 s (`poolstorm6.py`) hung 0 of 260, so no stack exists yet, and the child's stderr is
discarded. The child harness itself is not ruled out.

## Decomposition

surfaces: the child's `try`/`finally` in `poolchild5.py`; `Pool.stop` and `_teardown_signals` in `tools/jobserver/`
guards: a SIGINT burst landing as the build loop is entered, and while `pool.stop()` is entered
gap: a hang with no stop row has no witness; stderr and a stack are both missing
track: judgement — first a stack (faulthandler on SIGALRM, stderr kept), then which side owns it

## Required Fix

Capture a hung child's stack, then either fix the pool so a stop always starts and ends, or show that the harness
hangs and correct the harness.

## Out of Scope

Children that die before their copy (a KeyboardInterrupt past the child's own `finally`), and `UX-1649`.

## Acceptance Test

`poolstorm5.py <dir> 600 193`, with the hang's stack kept: 0 hung. Mutation: chosen once the cause is known.
