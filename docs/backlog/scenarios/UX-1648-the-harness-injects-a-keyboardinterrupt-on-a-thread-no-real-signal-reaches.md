# UX-1648: the harness injects a KeyboardInterrupt on a thread no real signal reaches

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1640` | **Found by:** the round-186 breaker, pass 6 (`walkseeds.py`, `walkwhy.py`, /mnt/project-files/round-186-breaker/) | **Serves:** R4 | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

With `UX-1535` and `UX-1558` out of `Harness.kept_out`, `walkseeds.py 100 160` reds 5 of 60 seeds (119, 120, 121,
130, 155) and seeds 0-59 red 1 (46), with "a controller final row defers its verdict to the broker's final row,
which never comes" or "the books end with no verdict and no reason". `walkwhy.py` on 46 and 120: both interrupts land
on a `Thread-N (stop)` actor. CPython runs a Python signal handler on the main thread only, so no real SIGINT raises
there; the walk reports an interleaving production cannot reach, and any walk that reaches those seeds reds.

`UX-1655` corrects the premise: the tracer stops the pool on its main thread, so a real signal does reach the
stopper. Lane 1's `_outside_the_step` (PR 374) holds the walk at 300 of 300 with this row's keep-out dropped.

## Decomposition

surfaces: `Harness._fault` and `_interruptible` in `tests/jobserver_harness.py`
guards: the walk over seeds 0-199 is green; an interrupt is only ever injected on the test's own thread
gap: the suite walks seeds 0-99, which miss 119..155 but not 46 under the breaker's settings; the difference is unmeasured
track: judgement — which seeds the fix owns is read off a replay, not the walk

## Required Fix

Inject `interrupt` only where `actor` runs on the main thread, and say which seeds the fix turned green; seed 119
also shows a main-thread interrupt at `PoolShutdown._close`, so replay it alone before calling it this row.

## Out of Scope

The storm mask leak (`UX-1649`).

## Acceptance Test

`walkseeds.py 0 200`: 0 red. Mutation: allow an off-main-thread interrupt again (seeds 46 and 120 red).

## Outcome
