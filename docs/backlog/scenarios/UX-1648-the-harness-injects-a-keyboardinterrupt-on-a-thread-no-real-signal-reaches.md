# UX-1648: the harness injects a KeyboardInterrupt on a thread no real signal reaches

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1640` | **Found by:** the round-186 breaker, pass 6 (`walkseeds.py`, `walkwhy.py`, /mnt/project-files/round-186-breaker/) | **Serves:** R4 | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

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

## Outcome (round 193, 2026-12-04) — 🟢 Done

**Premise:** falsified — `UX-1655` showed the stopper is the main thread, so a real SIGINT does reach it. The
seeds were real defects, not unreachable interleavings, and restricting injection to the main thread would have
hidden them.

### The gap, measured

The seeds' red signature ("the books end with no verdict and no reason") is `UX-1655`'s, which `early.py early`
reproduces with real signals. Seeds 46, 119 and 120 were already green before `UX-1655`: the blind verifier
reverted `shutdown.py` and they still read "0 red of 1". Lane 1's `_outside_the_step` (PR 374) had closed them.

### After

```text
$ python3 -m tests.jobserver_harness 0 200      # UX-1648 in no keep-out, round 193's tree
0 red of 200
real    0m15.419s
```

### Mutations verified red and reverted (0)

No guard of its own: the suite's walk holds the seeds.

### Deviation from the Required Fix

Not done. The harness still injects on any actor's thread: 259 interrupts land on its "shutdown" thread over seeds
0-199, all green. The Required Fix rested on the falsified premise, so the harness keeps the wider schedule.
