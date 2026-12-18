# UX-2252: the patched pool opens at the host's CPUs, not the ones the build may use

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2211 | **Found by:** UX-2216's rehearsal, CodSpeed x64 run 50274209033 (round 225) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** none — open; the Acceptance Test names the guard to write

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
