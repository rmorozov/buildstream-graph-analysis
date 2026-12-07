# UX-1937: the pool's capacity is resolved once at start, while the busy set follows the live affinity

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's brk379 finding 3 on PR #379 (UX-1662) head 1ba6bacea (`/mnt/project-files/steward-breaker-2026-12-04/brk379/REPORT.md`, `tick.py`); pre-existing, base keeps capacity 4 too | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`pool_capacity` is read once when the pool starts; the sampler reads the live affinity at every tick. Measured, affinity
0-3 narrowed to 3 by `taskset -a -p`: capacity stays 4 while the readings cover 1 CPU (max 1.0 < capacity - 1 = 3), so every
second tick adds until the ceiling. The ticks after the move were `null`, then `0.0, add, underload`. Not a regression of
UX-1662; the invariant "capacity equals the CPUs the build may run on" does not survive a narrowing.

## Decomposition

surfaces: where the controller takes its capacity (`PoolSpec`, `PoolController.__init__`) in `tools/jobserver/`
guards: a tick test that narrows the affinity mid-run and reads the decision
gap: capacity has no live read
track: bounded - re-resolve the capacity when the affinity key changes (the sampler already notices it), not on every tick

## Required Fix

In `tools/jobserver/controller.py`, after the affinity narrows or widens, the next decision is made against the new capacity.

## Out of Scope

The quota-versus-affinity mismatch (UX-1936); the null reading on the move tick (UX-1662's M1 re-baseline stays).

## Acceptance Test

`tick.py` (brk379): 0-3 to 3 with capacity 4 resolved at start: no `add` once the readings cover 1 CPU, the pool holds. Mutation: capacity kept from start (red).
