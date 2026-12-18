# UX-2275: the lab builds a topology at each N and arm, reaps every run, and refuses a saturated harness

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2271, UX-2272, UX-2273, UX-2274 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py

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

## Outcome

**Gap measured.** At base 259207504 `ls tools/vcpu` has no `lab.py`; `tests/dtlto_arms.py --help` has no `--model`;
nothing built a topology at an N, killed the leftovers of a run, or refused a lagging harness.

**Built.** `tools/vcpu/lab.py`: subreaper `Driver`, `Meter` (one accountant per (N, seed, affinity), t_cap held at the
full CPU count, a `MODELLED` marker file in its dir), the 50 ms `/proc` `Sampler`, `expand` (normal runs, C5a's three
affinity points at N 13, C5b's max-jobs = N runs, hook-off runs), `check_plan` (hook-off off `off` refused before bga
starts, P6-1), `harness_checks` (lateness, start_lag labelled `post-exec; spawn queue unmeasured`, spacing, done-to-EOF,
no_sample, drift, queued share, free runs, exit, window), `c5a`, `c5b`, `token_flow` (a cpu_psi withdrawal inside a
queued burst refuses only the moves), `Lab.write` (`bga-lab/1`, refuses a time-claim key), `--plan`, `--print`.
`tests/dtlto_arms.py --model SOCK [--wrapper-cap N] [--arms] [--burners]`; guide "Scenario lab (modelled)".
Review fixes: **reap scope** is every child the lab started but the meter, and their orphans (the lab is a subreaper):
a child is the lab's when its environ carries the driver's `BGA_LAB_DRIVER` tag, kept by start time once seen, so a
foreign child (an xdist worker's Chromium) is never counted, sampled or killed; SIGKILL, then WNOHANG polling for 5 s, a pid still there is `unreaped` (C6 names it)
and the next `mark` refuses. SIGTERM, SIGHUP and SIGINT unwind through `capture` and `execute`: the capture is killed,
the run reaped, the meters stopped, exit 128+n. A **hook-off run** is read for acct cost records only: its exit 1 with
no report (no hook, no START/END: tracer 259207504) is the expected end, `harness.exit` reads `expected`, no C check is
judged on it, `free_runs` is `n/a`. A stalled run reads `stalled: outlived by [pids]`. Per-pid `first`/`last` stamps
left lab.json; `order` joined the time keys.

**Close measured.** `python3 -m pytest -n 2 -q tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py`:
`45 passed in 15.93s`, after `git rebase --onto 259207504 e7cefdea7` (one conflict, `quality_reference.json`, re-adopted).
`ruff` clean; `dev_baseline.py` red only until commit (two S603 `Popen`, UX-2275). Real in the guard: the accountant,
`payload.c`, the host gcc (`cc1` 2 s then `as`: virtual_s 2.00, lag < 500 ms), `bga.cli` and the tracer (compile and
bwrap stubbed as UX-2273's guard stubs them), two planted C tools (children = affinity count / online count): 4, 2, 3
and 4, 4, 4. The orphan ignores SIGTERM and SIGHUP, calls setsid and sleeps 600 s. One manual `dtlto_arms.py --model`
over host clang and ld.lld: exit 0, one `lld` charge.

**Mutation table** (copy of lab.py, mutate, run the guard at `-n 2`, restore; 45 cases; final run `45 passed`):

| Mutation | Reddened | Count |
|---|---|---|
| SIGTERM instead of SIGKILL in the reap | grandchild, unreaped, pair, real-run orphan, real-run cases | 11 failed, 1 error, 34 passed |
| the reap never kills | the same | 13 failed, 1 error, 32 passed |
| no signal handlers on the lab | SIGTERM mid-run leaves capture, bst, sleeper, meter | 1 failed, 44 passed |
| hook-off exit must be 0 | hook-off exit 1 is expected | 1 failed, 44 passed |
| hook-off judged like any run | hook-off judges no check | 1 failed, 44 passed |
| stalled label dropped | stalled run names its outliving pids | 1 failed, 44 passed |
| `MODELLED` marker not written | meter dir says modelled | 1 failed, 44 passed |
| sampler first/last stamps kept | not in lab.json | 1 failed, 44 passed |
| `order` not a time key | TIME_KEYS | 1 failed, 44 passed |
| t_cap follows the affinity | manifests' N and t_cap equal across the three runs | 1 failed, 44 passed |
| start_lag from the gcc driver's START | the 2 s case (alone: 1 failed); the synthetic lag cases too | 13 failed, 32 passed |
| hook-off run allowed on auto | refused before bga starts, x3 arms | 3 failed, 42 passed |
| C5b silent | table case, real online-tool case | 2 failed, 43 passed |
| reap the meter too | next mark meets a dead meter | 14 failed, 1 error, 31 passed |
| `mark` ignores live children | grandchild and unreaped cases | 2 failed, 43 passed |
| the driver owns every child (no tag test) | a foreign child is not counted, sampled or killed | 1 failed, 4 passed |
| costs printed on a failed harness | refused run prints no costs | 1 failed, 44 passed |
| `wall_s` written to lab.json | no wall, delta or order; C5 real case | 2 failed, 43 passed |
| affinity not narrowed | planted tool reads 4, 4, 4; Cpus_allowed_list | 2 failed, 43 passed |
| `--model-no-hook` never passed | hook-off keeps `hook.so` | 1 failed, 44 passed |
| C5a flags any change, no c-form | 4, 2, 3 flagged; 8, 4, 8 not | 2 failed, 43 passed |
| `safe` builders = N | `safe` at 13 | 1 failed, 44 passed |
| drift / free runs / as folded / queued share / burst never refuse | each its own case | 1, 2, 1, 1, 1 failed |

**Deviations and readings owed.** make -j8 reading 8, 4, 8 is not flagged (a table, not a run: pool starvation at 2 CPUs
cannot be produced here); the Decision's "halve t_cap: the make -j8 case is flagged" does not hold, t_cap reds through
manifest equality. `off` has no jobserver, so its preload holds no gate: the Guard's "gate and not the hook" is UX-2273's
`fixed` case. No bst, bwrap, compiled hook, `acct(2)` or writable cpuset ran; the free-run count reads stub trace lines;
the DTLTO distributor was not charged (not a DTLTO-capable lld); `dtlto_argv` is guarded for the cap only. `BOUNDS` are
provisional (three reference repeats unrun). C1-C4 and the cost table are UX-2276's and UX-2277's; `c5a` and `c5b` live
here until checks.py exists. Surfaces beyond the declared four: `tools/vcpu/readers.py`, `tests/quality_baseline.json`,
`tests/quality_reference.json`. Size 1088 + 812 + 66 + 26 against ~800. An orphan that holds bst's stdout holds the
tracer's pipe until C4's deadline (121 s measured with the earlier guard orphan).
