# UX-2275: the lab builds a topology at each N and arm, reaps every run, and refuses a saturated harness

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2271, UX-2272, UX-2273, UX-2274 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The owner's scenario lab (UX-2270) runs real bst, make, ninja and the LLVM and GCC tools with fake work at N
virtual cores, to find corner cases and per-tool costs across graph topologies, with no speed claims. This row is
the driver that runs each topology at each N and arm.

## Decomposition

surfaces: tools/vcpu/lab.py, tests/dtlto_arms.py, docs/guides/jobserver.md, tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py
guards: the one named below, plus the lane's shared walk guard
gap: the row does not exist
track: an implementer track on the model its block names, in a worktree

## Required Fix

Build the row the Decision below names, to its Guard and Mutation.

## Decision

The row as UX-2270's Decision v4.3 shapes it; "v4's", "v3.1's" and the lettered sections name parts of that
Decision, which is the full record:

```text
UX-2275    the lab builds a topology at each N and arm, reaps every run, and refuses a saturated harness
Files:     tools/vcpu/lab.py, tests/dtlto_arms.py, docs/guides/jobserver.md,
           tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py
Size:      ~800 (lab ~550, dtlto_arms ~70, guide ~30, guard ~150)
Route:     v4's driver, plus: the /proc sampler (50 ms, every pid under the driver: comm, exe, ppid, Threads,
           Cpus_allowed_list, utime, stime; its own CPU recorded); C5a's three affinity points per (family, arm)
           at N 13 on the first seed, set by sched_setaffinity on the lab before bga starts (a child cgroup's
           cpuset too when writable), the manifest's N and t_cap held at the full run's; the DTLTO points with
           BST_TRACE_WRAPPER_CAP popped (all three extra); C5b's runs at N 13 and 64 with max-jobs = N; the
           hook-off cost run per (topology, N) chosen for costs, on the `off` arm only, through UX-2273's
           --model-no-hook (no existing mode drops only the hook: pass 6); k seeds with jitter; start_lag
           labelled post-exec (P6-2) and the queued share; three-repeat reference bounds and per-element overhead for C4
Guard:     v4.1's, plus: the planted affinity tool's children read 4, 2, 3 at the three points and C5a flags it;
           a make -j8 that reads 8, 4, 8 (pool starvation at 2 CPUs, the meter held) is not flagged; t_cap in the
           manifest is equal across the three runs; a planted sysconf(_SC_NPROCESSORS_ONLN) tool reads 4 at all
           points, C5a passes it and C5b lists it as suspect at N 13; a cc1 of 2 s then as has start_lag of
           milliseconds, labelled post-exec; the hook-off run's LD_PRELOAD holds the gate and not the hook; a
           plan asking a hook-off run on auto is refused before bga starts
Mutation:  halve t_cap with the affinity (the make -j8 case is flagged: reds); also start_lag from the driver's
           START (the 2 s case refuses: reds), a hook-off run allowed on auto (reds), C5b silent on the online-sized tool (reds)
Class:     product
Invariant: no process of run i alive at run i+1's mark (the orphan case)
Proof:     v4.1's
Model:     sonnet high (dev_track_model.py: a written Decision)
```

## Out of Scope

Speed claims and calibration to a real host (the owner's re-scope, UX-2270); contention, which fake work cannot model.

## Acceptance Test

The guard in the block above passes, and its named mutation reddens it (the `falsify` skill).
