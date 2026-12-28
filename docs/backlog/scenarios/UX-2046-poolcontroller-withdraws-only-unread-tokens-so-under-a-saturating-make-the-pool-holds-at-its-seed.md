# UX-2046: PoolController withdraws only unread tokens, so under a saturating make the pool holds at its seed

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1858 | **Found by:** UX-1858 instrument, round 213 lane B | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_gates_win_is_read_as_peak_and_cores_busy.py

## Motivation

Found by UX-1858's instrument. `sim.py 4 2 3` (ceiling 4, capacity 2, seed 3): peak 4, pool `[3,3,...]`, busy_over
58/59. Capacity is not enforced under saturation: the opening seed `min(ncpu-1, max_jobs-1)` exceeds capacity.

Perhaps the same mechanism, not checked: on `02ddb4cde` a memory withdraw that was due stayed held for 24 ticks in a row while no build
ended (a 900 MB hog in a 1.5 GB cgroup, 4 builders, `--jobserver 6`, 1 s jobs; round 277's breaker). There was no OOM kill.

## Decomposition

surfaces: PoolController (tools/jobserver), sim.py
guards: the UX-1858 simulator at capacity 2
gap: the pool's occupancy is not bounded by its capacity under saturation
track: judgement - the controller's mechanism is the architect's

## Required Fix

Enforce capacity under saturation: the pool's occupancy does not exceed its capacity. The mechanism is the track's to
choose; the seed is one candidate.

## Out of Scope

Out of scope: the cores-busy readings (UX-1858).

## Acceptance Test

`sim.py 4 2 3` peaks at no more than 2. Mutation: withdraw only unread tokens (the pool holds at 3, red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3762`](UX-3762-for-a-while-the-pool-runs-more-jobs-than-it-has-slots.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): 40 ticks over capacity, empty FIFO, ceiling 4 capacity 2 seed 3; the sim test (pool held at 3, 58/59 over) still passes. Patched mode's tickets not run under a saturating make; the 24-tick memory hold not checked.

```text
capacity 2: pool 3 {('withdraw_held', 'busy_over')}
```
