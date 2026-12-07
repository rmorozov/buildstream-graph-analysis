# UX-1938: an affinity that changes on every tick makes every busy read None, and tick() then skips the PSI withdrawals too

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's brk379b on the UX-1662 M1 fix, head 1d941329b (`/mnt/project-files/steward-breaker-2026-12-04/brk379b/REPORT.md`, finding 1; `churn.py`); a regression of #379's M1 fix, base withdrew | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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
