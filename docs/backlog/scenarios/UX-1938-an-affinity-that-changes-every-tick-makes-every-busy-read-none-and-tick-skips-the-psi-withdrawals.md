# UX-1938: an affinity that changes on every tick makes every busy read None, and tick() then skips the PSI withdrawals too

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's brk379b on the UX-1662 M1 fix, head 1d941329b (`/mnt/project-files/steward-breaker-2026-12-04/brk379b/REPORT.md`, finding 1; `churn.py`); a regression of #379's M1 fix, base withdrew | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_psi_withdraws_on_a_tick_with_no_busy_reading.py`

## Motivation

The M1 fix re-baselines when the affinity key changes, so `_sample_busy_cores` returns None on the move tick. `tick()` acts
on PSI only inside `if busy_cores is not None` (controller.py ~349), so a set that changes at every 0.25 s tick makes
every tick `no_sample` and drops the PSI withdrawals with it. Measured (`churn.py`: a `sh` loop flips the controller pid
between CPU 2 and 3 every 0.3 s, 16 ticks, capacity 1, scripted PSI avg10=90, bound 10): head pool 2 to 2, moves 0,
no_sample 16 of 16 (2 of 2 runs) on memory PSI and on CPU PSI; base 2 to 0 (memory_psi, then pool_floor; cpu_psi). Idle,
capacity 4: head 2 to 2 with no add, base 2 to 3. A flip every 0.6 s still withdraws; reachability is why it is Low.

## Decomposition

surfaces: `PoolController.tick` in `tools/jobserver/controller.py`
guards: the M1 guard (`test_the_pool_capacity_is_the_cpus_the_job_may_use.py`), a churn case with PSI present
gap: the PSI path is gated on the CPU reading
track: bounded - keep the PSI withdrawals running when busy is None

## Required Fix

In `tools/jobserver/controller.py`, a None busy reading skips only the busy-based decision; the CPU and memory PSI withdrawals run on every tick.

## Out of Scope

Re-baselining itself (stays, it closed M1); the hysteresis streak across a re-baseline (a harmless observation in brk379b); capacity resolution (UX-1937).

## Acceptance Test

`churn.py` (brk379b): affinity flipped every tick, memory PSI 90 and CPU PSI 90: the pool goes 2 to 0 as on base. Mutation: the PSI path inside the `busy_cores is not None` branch again (red).

## Outcome (round 215, 2026-12-11) — 🟢 Done

**Premise:** held — an affinity flipped every tick reads busy None on every tick, and PSI 90 withdraws nothing.

### The gap, measured

```text
$ python3 measure.py  # scratch, the guard's scenario; run in a main ca6573be worktree, then on the branch
UX-1938 flip every tick, cpu psi 90: pool [2, 2, 2, 2] causes ['no_sample', 'no_sample', 'no_sample', 'no_sample']
UX-1938 flip every tick, memory psi 90: pool [2, 2, 2, 2] causes ['no_sample', 'no_sample', 'no_sample', 'no_sample']
```

The PSI check sat inside `if busy_cores is not None`, so the re-baseline on every move also switched the PSI withdrawals off.

### After

```text
UX-1938 flip every tick, cpu psi 90: pool [1, 0, 0, 0] causes ['cpu_psi', 'cpu_psi', 'pool_floor', 'pool_floor']
UX-1938 flip every tick, memory psi 90: pool [1, 0, 0, 0] causes ['memory_psi', 'memory_psi', 'pool_floor', 'pool_floor']
```

PSI over its bound withdraws on every tick; a None busy reading skips only the busy-based add, hold and withdraw.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | the PSI test back inside `busy_cores is not None` | both axes, 2 of 2 |

### Deviation from the Required Fix

None.

```text
touching selector (282 files) at ca6573be: 7530 passed, 79 skipped; 13 red only before `dev_records.py fetch`, 100/100 after
```
