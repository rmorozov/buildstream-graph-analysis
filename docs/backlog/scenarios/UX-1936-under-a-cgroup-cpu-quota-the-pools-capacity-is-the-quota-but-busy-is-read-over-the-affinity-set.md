# UX-1936: under a cgroup cpu quota the pool's capacity comes from the quota but busy is read over the whole affinity set, so foreign load the quota never charges starves the pool to its floor

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's brk379 M2 on PR #379 (UX-1662) head 1ba6bacea (`/mnt/project-files/steward-breaker-2026-12-04/brk379/REPORT.md`, finding 2; `quota.py`) | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

PR #379 (UX-1662) sizes the pool by `pool_capacity`, which is `usable_cpus()`: min(affinity, cgroup `cpu.max`). The
controller still reads busy over every affinity CPU, foreign tenants' work included. Measured on a 4 vCPU box, cgroup v1
cfs 200000/100000 (quota 2) and affinity 0-3: two foreign busy loops outside the cgroup on CPUs 0-1, one job loop inside
it (1 of its 2 quota CPUs used). Head: capacity 2, `[3.0, withdraw, busy_over, pool 1 to 0]`, then `pool_floor` on 3 of 3
ticks. Base: capacity 4, `in_band` hold at pool 1 on 4 of 4 ticks. Three foreign loops and no job loop: head withdraws to
the floor, base holds. The Required Fix of UX-1662 says "busy and capacity count one set"; with a quota that holds only
for the affinity.

## Decomposition

surfaces: `PoolController._sample_busy_cores` and `read_cpu_sample` in `tools/jobserver/controller.py`, `pool_capacity`
guards: `tests/unit/test_the_pool_capacity_is_the_cpus_the_job_may_use.py` (13 on the PR head), a quota case with foreign load
gap: no reading of what the quota charges; capacity and busy name different sets under a quota
track: judgement - the cgroup's own usage (`cpuacct.usage` / `cpu.stat usage_usec`) against the quota, or capacity back to the affinity; the choice is the row's

## Required Fix

Under a cpu quota the busy reading and the capacity count the same thing: what the quota charges, so load the quota never charges does not withdraw a token.

## Out of Scope

The affinity-move re-baseline (UX-1662's M1, closed on the PR); capacity resolved once at start (UX-1937); per-thread affinity (a suspect in brk379, not reproduced).

## Acceptance Test

`quota.py` (brk379): cfs quota 2, affinity 0-3, two foreign loops on CPUs 0-1 and one job loop inside: the pool holds at 1, no `busy_over`, 3 of 3 ticks. Mutation: busy read over the affinity again (red).
