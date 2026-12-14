# UX-2046: PoolController withdraws only unread tokens, so under a saturating make the pool holds at its seed

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1858 | **Found by:** UX-1858 instrument, round 213 lane B | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_gates_win_is_read_as_peak_and_cores_busy.py

## Motivation

Found by UX-1858's instrument. `sim.py 4 2 3` (ceiling 4, capacity 2, seed 3): peak 4, pool `[3,3,...]`, busy_over
58/59. Capacity is not enforced under saturation: the opening seed `min(ncpu-1, max_jobs-1)` exceeds capacity.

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
