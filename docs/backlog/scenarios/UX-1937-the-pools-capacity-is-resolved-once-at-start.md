# UX-1937: the pool's capacity is resolved once at start, while the busy set follows the live affinity

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's brk379 finding 3 on PR #379 (UX-1662) head 1ba6bacea (`/mnt/project-files/steward-breaker-2026-12-04/brk379/REPORT.md`, `tick.py`); pre-existing, base keeps capacity 4 too | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_pool_capacity_follows_an_affinity_move.py`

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

## Outcome (round 215, 2026-12-11) — 🟢 Done

**Premise:** held — affinity 0-3 narrowed to 3 on an idle host: capacity stays 4 and the pool adds to the ceiling.

### The gap, measured

```text
$ python3 measure.py  # scratch, the guard's scenario; run in a main ca6573be worktree, then on the branch
UX-1937 affinity 0-3 -> 3, idle: capacity 4 pool 4 actions ['hold', 'hold', 'hold', 'add', 'add', 'add']
```

Capacity was resolved once at start, so a 0.0 reading on one CPU reads below `capacity - 1 = 3` and every second tick adds.

### After

```text
UX-1937 affinity 0-3 -> 3, idle: capacity 1 pool 1 actions ['hold', 'hold', 'hold', 'hold', 'hold', 'hold']
```

With no `--jobserver-capacity` the PoolSpec passes `cpu_budget`, and the controller re-reads it when the sampler's affinity ids change (not every tick). Capacity follows to 1 and the pool holds; widening reads 4 and adds again. An explicit capacity is never re-read.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | `self.capacity, ... = self._budget()` -> `_, ... = self._budget()` (capacity kept from start) | `test_a_narrowed_affinity...`, 1 of 3 |

### Deviation from the Required Fix

None.

```text
touching selector (282 files) at ca6573be: 7530 passed, 79 skipped; 13 red only before `dev_records.py fetch`, 100/100 after
```
