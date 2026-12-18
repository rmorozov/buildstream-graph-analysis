# UX-1936: under a cgroup cpu quota the pool's capacity comes from the quota but busy is read over the whole affinity set, so foreign load the quota never charges starves the pool to its floor

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's brk379 M2 on PR #379 (UX-1662) head 1ba6bacea (`/mnt/project-files/steward-breaker-2026-12-04/brk379/REPORT.md`, finding 2; `quota.py`) | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_under_a_quota_busy_is_what_the_quota_charges.py`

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

## Outcome (round 215, 2026-12-11) — 🟢 Done

**Premise:** held — cfs quota 2, affinity 0-3, foreign load on CPUs 0-1 and the job's 1 CPU: busy read 3.0 against capacity 2.

### The gap, measured

```text
$ python3 measure.py  # scratch, the guard's scenario; run in a main ca6573be worktree, then on the branch
UX-1936 quota 200000 100000 job 1.0: capacity 2 [(None, 'no_sample', 1), (3.0, 'busy_over', 0), (3.0, 'pool_floor', 0), (3.0, 'pool_floor', 0)]
```

Busy is read over the four affinity CPUs, foreign work included, so the pool withdraws its one token on the first reading and sits at the floor.

### After

```text
UX-1936 quota 200000 100000 job 1.0: capacity 2 [(None, 'no_sample', 1), (1.0, 'in_band', 1), (1.0, 'in_band', 1), (1.0, 'in_band', 1)]
UX-1936 quota 250000 100000 job 2.5: capacity 2 [(None, 'no_sample', 1), (2.0, 'in_band', 1), (2.0, 'in_band', 1), (2.0, 'in_band', 1)]
```

`cpu_budget()` names the binding quota's cgroup (`cpu.stat` usage_usec on v2, `cpuacct.usage` on a v1 `cpu,cpuacct` mount); the controller reads busy there, scaled by capacity/quota, so the job's 1.0 is in band 3 of 3 ticks and a fully used 2.5 quota reads 2.0, not over. A quota at or above the affinity, or a v1 mount with no cpuacct, keeps the affinity read.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | `if self._usage:` -> `if False:` (busy over the affinity again) | `test_foreign_load...` and the fractional case: `(3.0, 'busy_over', 0)`, 2 of 6 |
| A2 | the `* capacity / quota` scale dropped | `test_a_fractional_quota...`: 2.5 > capacity 2, 1 of 6 |

### Deviation from the Required Fix

None. The usage file is opened with `regular_file`, so it joins `_SITES` in `test_the_pool_never_holds_more_than_its_ceiling.py`. Per D3 nothing enforces through the cgroup; this reads only. The guard's first draft held `/proc/stat` totals constant, so the A1 mutation reddened on `no_sample` rather than `busy_over`; the totals now grow per tick and A1 reads `busy_over`.

```text
touching selector (282 files) at ca6573be: 7530 passed, 79 skipped; 13 red only before `dev_records.py fetch`, 100/100 after
```

Codex on #415: a quota under one CPU on one affine CPU now binds (the exact quota is compared before clamping); the guard is `test_a_quota_under_one_cpu_binds_on_one_cpu`, red with the clamp restored.
