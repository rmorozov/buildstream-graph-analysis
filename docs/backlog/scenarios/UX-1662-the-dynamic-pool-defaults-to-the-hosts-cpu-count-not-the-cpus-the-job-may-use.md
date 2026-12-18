# UX-1662: the dynamic pool's capacity defaults to `os.cpu_count()`, so an affinity-confined host gets a pool sized for the whole machine

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** CodSpeed macro runner measurement, 2026-12-04 | **Serves:** a build on a CI container, k8s pod or cpuset-confined runner | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `test_the_pool_capacity_is_the_cpus_the_job_may_use.py`

## Motivation

bga-bench runs 47395108396, 47396192307, 47396845598 (2026-12-04): a KVM guest with 16 vCPUs whose affinity mask allows 8.

```text
Cpus_allowed_list 8-15      nproc -> 8      taskset -c 0-15 nproc -> 8
$ examples/11-serial-giant/graviton_arms.sh diag      # one `bga capture run --jobserver auto`, 1800 lines
giant-peak 14   (and 13)    on 8 usable CPUs
```

`tools/jobserver/controller.py:165` and the report's `"capacity"` (`tools/bst_native_build_tracer.py` ~11549) read
`os.cpu_count()`; `PoolSpec(capacity=jobserver_capacity)` passes None without `--jobserver-capacity`. The tracer's
`usable_cpus()` (affinity, then the tightest cgroup quota) was already there.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py`, `tools/jobserver/controller.py`
guards: `tests/unit/test_the_pool_capacity_is_the_cpus_the_job_may_use.py`
gap: the default reads the host, not the job
track: judgement

## Required Fix

`pool_capacity(requested)` returns the flag or `usable_cpus()`; the `PoolSpec` and the report's `capacity` both call it.
The controller's own None fallback reads the affinity (`_affine_cpus`), not `os.cpu_count()`.
The controller's busy cores come from the affinity's own `cpuN` lines (`affine_*` in `read_cpu_sample`), so
busy and capacity count one set; the report's host-wide series is unchanged.

## Out of Scope

- `usable_cpus()`'s own `os.cpu_count()` fallback: it runs only where `sched_getaffinity` is missing.
- Cgroup quotas in the controller's fallback: the tracer always resolves a number before the controller sees None.

## Acceptance Test

`tests/unit/test_the_pool_capacity_is_the_cpus_the_job_may_use.py` pins affinity to 8 of 16 and asserts the resolved
capacity, the cgroup-quota case, the explicit flag, the controller fallback, that both call sites use `pool_capacity`, and that load on CPUs outside
the mask reads 0 busy cores.

## Outcome

The gap measured: see Motivation (`giant-peak 14` and `13` on 8 usable CPUs).

The close measured:

```text
$ python3 -m pytest -q tests/unit/test_the_pool_capacity_is_the_cpus_the_job_may_use.py
6 passed
```

Mutation table:

| mutation | red | count |
|---|---|---|
| `pool_capacity` returns `requested or os.cpu_count() or 1` | default, quota tests | 2 failed, 3 passed |
| report's `"capacity"` back to `args.jobserver_capacity or os.cpu_count() or 1` | call-site test | 1 failed, 4 passed |
| `PoolSpec(capacity=jobserver_capacity)` | call-site test | 1 failed, 4 passed |
| controller fallback back to `os.cpu_count()` | controller test | 1 failed, 4 passed |
| controller busy back to the host-wide `cpu ` line | busy test: `8.0 == 0.0` | 1 failed, 5 passed |

Not measured: the runner's `giant-peak` after the fix (needs the CodSpeed runner).

Review fix M1 (Codex r4819257248, breaker brk379): the affinity moved between two ticks and the delta spanned two CPU sets.

Restores: busy and capacity count the same CPU set at every tick. `read_cpu_sample` carries the sampled ids
(`affine_ids`); the controller keys `_cpu` on (affine or host-wide, ids) and returns None on a change, so no delta spans two sets.

The gap measured (breaker): idle moves read 15.6, 50.4 and -38.95 busy cores; through `tick()` at capacity 1 a move
CPU 3 to CPU 2 read 51.7 and withdrew a token that never came back.

```text
$ python3 -m pytest -q tests/unit/test_the_pool_capacity_is_the_cpus_the_job_may_use.py tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py
223 passed
```

| mutation | red | count |
|---|---|---|
| `if was_which != which:` to `if False:` (the old carry-over) | 4 of 5 move cases and the baseline test; the move to CPU 2 read 33.972 | 5 failed, 8 passed |

Not reddened by that mutation: host-wide to an affinity (an idle host reads inside the bound either way).
