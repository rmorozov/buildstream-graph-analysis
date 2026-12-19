# UX-2252: the patched pool opens at the host's CPUs, not the ones the build may use

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2211 | **Found by:** UX-2216's rehearsal, CodSpeed x64 run 50274209033 (round 225) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** tests/unit/test_the_patched_ceiling_reads_usable_cpus.py

## Motivation

`resolve_jobserver_ceiling` sizes `auto` at `os.cpu_count()` (`bga/cli.py`), and `UX-2211` opens the patched pool
at `capped_width(ceiling, share) - 1`, skipping `UX-1283`'s max-jobs cap. On CodSpeed x64 the job may run on 8 of
16 vCPUs (`affinity: allowed 8-15 of 16`), so the patched giant read peak 16 on 8 CPUs, three repeats of three:

```text
giant off      peak 8   cpu 112/109/108 s  wall 35.80/33.70/33.87 s   (--builders 2)
giant auto     peak 8   cpu 112/113/113 s  wall 35.78/36.00/36.02 s   (--builders 2)
giant patched  peak 16  cpu 122/123/121 s  wall 36.19/36.56/36.37 s   (--builders 8, --bst-patch jobserver)
```

The dynamic pool's capacity already reads `usable_cpus()` (`UX-1662`); the ceiling and the patched seed do not.

## Decomposition

surfaces: `bga/cli.py` (`resolve_jobserver_ceiling`), `tools/bst_native_build_tracer.py` (`usable_cpus`)
input classes: an affinity narrower than the host, a cgroup quota below the affinity, neither
journey: the patched capture (`UX-2211`, `UX-2216`)
guards: the ceiling case per input class
gap: the ceiling reads `os.cpu_count()`
track: lane P (the patched pool is safe), before `UX-2216`'s final reading

## Required Fix

`auto`'s ceiling is `usable_cpus()` (affinity, then the cgroup quota), as the controller's capacity is, so the
patched seed is at most `usable - 1`.

## Out of Scope

Stock `auto`'s seed, which `UX-1283` already caps at max-jobs - 1.

## Acceptance Test

`resolve_jobserver_ceiling('auto', ..., patched=True)` under a 2-CPU affinity of a 16-CPU host returns ceiling 2,
seed 1; mutation: `os.cpu_count()` back, and the case reds. Then `graviton_arms.sh patched` on CodSpeed x64 reads
the patched giant at peak 8.

## Decision

`resolve_jobserver_ceiling`'s `auto` reads `usable_cpus()` (lazy import, only when `cpu_count` is None; the
`cpu_count` seam stays). The ceiling flows to the tracer as `--jobserver N`, which is `seed_width` for the patched
seed (`UX-2211`), so no second read exists on that path. One edit, in `bga/cli.py`.
Callers: `_translate_capture_jobserver` (x2, `capture run`) and `bga_snapshot.take_snapshot` pass no `cpu_count`: they
get the fix. Tests pass `cpu_count=`: unchanged. Other `os.cpu_count()` reads, left: `usable_cpus`/`cpu_budget`'s
fallback when `sched_getaffinity` is missing, `controller._affine_cpus` (same, monitor), `jobserver_preflight`'s
`host_cpus` and `bga_snapshot`'s `nproc=` (reports of the host, not a seed), `_run_context_common.host_cpu_count`
(affinity first; a field, not a seed). Stock `auto` shares the ceiling, so it also narrows to usable: its seed stays
`min(cores-1, ...)`, capped by max-jobs.
Proof: the guard fakes affinity (2 of 16), a quota (3 under an affinity of 8) and neither, reads
`resolve_jobserver_ceiling('auto', ..., patched=True)`; mutation `os.cpu_count()` back reds it.

## Outcome

**Gap measured** (base `75abaa3f5`, `resolve_jobserver_ceiling('auto', ...)` reading `os.cpu_count()`; host faked 16, affinity 2):
patched ceiling 16, seed 15 on 2 CPUs; the guard's affinity, quota and neither cases read 16/16/16 against usable 2/3/16.

**Close measured**: one edit in `bga/cli.py`, `auto` reads `usable_cpus()` through `_import_tool`, `cpu_count=` seam kept;
`tests/unit/test_the_patched_ceiling_reads_usable_cpus.py` (5 tests: affinity 2 of 16 -> `('auto', 2, 1)`, quota 3 under
affinity 8 -> 3/2, neither -> 16/15, stock unpatched `usable - builders`, the capture argv `--jobserver 2 --jobserver-seed 1`).
`test_the_patched_pool_seeds_its_full_width.py`'s helper patches `tracer.usable_cpus` where it patched `os.cpu_count`.
Stock `auto` tests (`test_the_snapshot_records_the_jobserver`, `test_the_pool_follows_the_machine`): green, 59 passed.
`dev_sizes.py --check`: ok, `bga/cli.py` file_lines unchanged (the removed `None` branch paid for the import).
Touching run (242 files, `-n 2`): 6464 passed, 5 failed, none from this change: `UX-2220` declares judgement and derives
mechanical (3 tests read `--check`), and `test_the_selection_is_a_fraction_of_the_suite` reads max 242 against the
recorded 240 (a new file naming `bga.cli` joins the selection).

Every `os.cpu_count()` on the seed path: the ceiling reaches the tracer as `--jobserver N` and is `seed_width`
(`UX-2211`), so the resolver was the only read; `usable_cpus()`/`cpu_budget()` and `controller._affine_cpus` fall back to
it only without `sched_getaffinity`; `jobserver_preflight`'s `host_cpus` and `bga_snapshot`'s `nproc=` report the host.
Callers: `_translate_capture_jobserver` (two sites) and `take_snapshot` pass no `cpu_count`, so both take the fix.
The CodSpeed x64 reading (`graviton_arms.sh patched`, giant at peak 8) is lane R's, not taken here.

| Mutation | Reddened | Count |
|---|---|---|
| `_import_tool(...).usable_cpus()` -> `os.cpu_count()` | the guard (neither case passes: 16 = 16) | 4 failed, 1 passed |
| same, with the four jobserver files | guard and `test_the_patched_pool_seeds_its_full_width` | 11 failed, 48 passed |
| -> `len(os.sched_getaffinity(0))` (no quota) | `quota-below-affinity` | 1 failed, 4 passed |

**Deviation:** stock `auto` shares the ceiling, so it narrows to usable CPUs too (Out of Scope named only its seed formula, which is unchanged; `UX-1283`'s max-jobs cap already bounded it on CodSpeed x64, peak 8). `cli.md` and `json-contracts.md` now say usable CPUs.
