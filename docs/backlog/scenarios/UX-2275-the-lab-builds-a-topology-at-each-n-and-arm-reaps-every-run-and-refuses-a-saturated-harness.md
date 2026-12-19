# UX-2275: the lab builds a topology at each N and arm, reaps every run, and refuses a saturated harness

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2271, UX-2272, UX-2273, UX-2274 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_nothing_the_lab_starts_outlives_it.py, tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py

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

**Gap measured.** Pass 4 on 23f3cfe86 (v4.4's F1-F8): an orphan in its own session escaped the subreaper's reap to ppid
1 (P1); a reused OUT's stale manifest was read on existence; QUIT, USR1 and the rest killed the lab outside `execute`'s
finally; the meter's Popen-to-registration window was open; lab.json was `write_text`. Decisions v4.5 (a cgroup v2 per
run), v4.6 (CI wrapper, ack, sweep flock, depth counter) and v4.7 (Python shim, `lab_root`, main-thread re-raise).

**Built.** `tools/vcpu/runcg.py`: mount and own-cgroup discovery, identity through /proc/self (refused when it is not
getpid's), the refusal probe (mkdir, cgroup.kill and cgroup.events present else `kernel <uname -r>`, a throwaway shim's
join, populated 0, rmdir; any errno names its step), the Python `-c` shim acking `joined` on any fd, cgroup.kill with a
POLLPRI `populated 0` wait and an EBUSY loop, the sweep (same pid namespace, same uid or root, parent-dir flock with
LOCK_NB polling, ENOENT/ENODEV `already swept`, 1 s then `stuck`, every leftover named), `--sweep [CGROUP]`. `lab.py`:
TAG, subreaper, strays and reap retired; `critical()` is a process-wide depth counter, the handler defers inside it and the
outermost exit re-raises on the main thread (a thread's next section waits for that); the unwind set is HUP INT QUIT TERM
USR1 USR2 IO PWR STKFLT XCPU RTMIN..RTMAX, only where the disposition is still the default; OUT/<topo>/.lab.lock opened
O_RDONLY|O_CREAT (`Busy`), stale meters/* with MODELLED and lab.json.*.tmp removed under it; meter Popen and
registration in one section, manifest accepted only from the Popen pid with a new nonce, exit proven by its pidfd; each
capture born in run-<k> through the shim, C6 `outlived` = cgroup.procs at exit, then Popen pid killed, cgroup.kill,
populated 0, rmdir, `unreaped` refusing the next mark; the Sampler reads run-<k>/cgroup.procs and records `nspid`
(host first), `start` (wall s via CLOCK_REALTIME - CLOCK_BOOTTIME) and `boot_shift`; `write_json` moved here (one
section, fsync); `drive` is main's run. `accountant.py`: `--control-dir`, `peer_nspid` per charge row, signals unblocked
at entry; `free_runs` matches the vector's last pid. `tools/ci_lab_cgroup.sh`, ci.yml (five steps wrapped, `Lab root
cells`), Makefile `-m "not lab_root"` (the census still runs under it), the `lab_cgroup` fixture with the `sudo -n`
fallback and two declared reasons, the `lab_root` marker.

**Close measured.** Root, kernel 6.18.44, cgroup2 at /sys/fs/cgroup/unified, `-n 2`: walk, lab and cost guards
`189 passed` (`-m "not lab_root"`) and `22 passed` (`-m lab_root`). As uid 65534: no delegation, `124 passed, 65
skipped` (65 `no delegated cgroup2 with cgroup.kill here`; unfiltered 87, plus 22 `not root: acct cells`, both
declared); in a chowned cgroup, `189 passed`, the 15 SIGKILL walk cells 6 x 15 passed. After every run: 0 bga-lab-*
cgroups, 0 /tmp/bga-lab-* dirs, no planted sleeper alive. The walk: 15 steps x (a seeded unwind signal, x3 at the five
finally steps; SIGKILL then a second start), 300 orphans plus one under `unshare -p -f` named 302 in C6.

**Pass 10 (fixups).** `start()` sweeps before `clean_out`, so a dead lab's meter is killed before its dir goes;
`lab.rmtree` retries ENOTEMPTY 50 x 0.02 s and reports `left: <errno>` rather than raising; `Lab.run_dir` removes a
stale runs/<id> once, after the sweep, under the OUT lock; `Lab.document()` and one `write_json` (subclasses extend the
doc). The `Lab root cells` step passes `BGA_EXPECT_DEV="$BGA_EXPECT_DEV"` through `sudo -n env`, and a `-m lab_root`
session fails on any skip past `LAB_ROOT_SKIPS` (the 2 v1-freezer cells). Read-only cgroup2 in a private mount
namespace: before `2 passed, 9 skipped` rc 0; after rc 1 (census) and `9 errors` rc 1 (BGA_EXPECT_DEV). The live-Meter
micro rig read 150 of 150 removed here before and after; the refilled-dir cell is the one that discriminates.

**Pass 6 (fixups).** The OUT lock is held from the first `start` to `close`, past `write`: a rerun on the OUT is `Busy`
and never deletes a finished lab's run dir before its lab.json (race.py). Under `-m lab_root` with BGA_EXPECT_DEV a
call-phase skip counts against `LAB_ROOT_SKIPS` (`conftest.tally`): ENOSYS acct and a failing `mount` on PATH, rc 0 at
the base, rc 1 after. Walk, lab and cost guards: `196 passed` at `-n 2` (root; uid 65534 in a chowned cgroup), `24
passed` under `-m lab_root -p no:xdist` with BGA_EXPECT_DEV.
**Codex pass 3.** `tools/vcpu/ident.py` keys every process (sandbox, pid, start); each meter row carries its `life`.

**Mutation table** (copy, mutate, run the named cells at `-n 2`, restore from the copy):

| Row | Mutation | Reddened | Count |
|---|---|---|---|
| A4, v4.4 F1 | the shim joins nothing (capture born in the parent) | 300-orphan cell | 1 failed |
| A2, v4.4 F3 | the sweep skips cgroups | every SIGKILL walk cell | 9 failed, 6 passed |
| v4.4 F3 | unwind set back to TERM, HUP, INT | QUIT and RT walk cells | 5 failed, 10 passed |
| A7 | pthread_sigmask block in `critical()` | capture's SigBlk != 0 | 4 failed |
| A9, v4.6 4 | teardown not a section / a bool flag for the depth | meter_stop x3 / nested section | 1 failed each |
| v4.4 F2, F5 | manifest read on existence / O_RDWR on .lab.lock | stale manifest at meter_popen / both 65534 cells (root 0444 lock) | 1 / 2 failed |
| v4.4 F7, L3 (v4.5) | write_json writes in place / no lab.json.*.tmp sweep | RLIMIT_FSIZE cell | 1 failed each |
| L2 (v4.5), v4.6 3 | sweep ignores pidns / no flock, no ENOENT tolerance | other namespace / two sweepers x 50 | 1 failed each |
| delegation, v4.6 1 | probe refuses only on EACCES / only mkdirs | EROFS remount / 65534 outside its subtree | 1 failed each |
| v4.6 1, P9-1 | the reason skips under BGA_EXPECT_DEV | the 65534 pytest cell | 1 failed |
| v4.6 5-8 | exit code, not the ack / /proc/<getpid()> / uid-0 leftover dropped / no presence check | removed cgroup / `unshare -p -f` / 65534 sweep / hidden cgroup.kill | 1 failed each |
| L1 (v4.6), A5 | the sweep waits 5 s per dir / a timeout read as empty | frozen stale member / past REAP_S 1 s | 1 failed each |
| P9-2 | v4.6's dash shim (`>&"$1"`) | fd 13 and 25 (BGA_EXPECT_DEV: the fixture's probe fails) | 2 errors |
| P9-4, P9-5, P10-2 | the thread raises SystemExit itself / ALRM back in the set / `clean_out` before the sweep / one plain `shutil.rmtree` | TERM in the Sampler's section / ALRM / order cell / refilled meter dir | 1 failed each |
| P10-4, P10-5, P10-6 | `BGA_EXPECT_DEV` dropped / `lab_root` census off / lab.json replaced again / stale run dir kept | ci.yml / read-only cgroup2 / write-once / rerun | 1 failed each |
| CI job 155750003519 | `staged` yields REPO (no 0755 copy): the runner's checkout is 0700 to 65534 | the tree copied under a 0700 dir, run as root | 6 failed, 6 passed (12 passed after) |
| Codex #427 pass 2, 1 | `run_verdict` reads the harness alone / `settle` resets `passed` on the harness | harness passes, C2 fails (escape) | 1 failed, 1 passed each |
| A3/A8, P6-3 | free_runs on the host pid alone / `teardown` closes the OUT lock again | nested pid ns / second lab on the OUT | 1 failed each |
| Codex #427 1, 2 + breaker | `files` only / no XDG_CACHE_HOME, `cachedir:` or removal / link kept verbatim / no escape refusal / rmtree on a link / `left: None` / outside critical / unquoted | dir symlink / two runs' caches / abs_in / `..`, `../outside` / linked cache / no strerror / depth 1 / `a b: c` | 1 failed each (3 for the escape) |
| P6-2 | the root census reads setup skips (the base) / `tally` drops the call phase | ENOSYS, mount / + the tally cell | 2 / 3 failed |
| L3 (v4.6) | the meter ignores --control-dir | socket outside the control dir | 4 failed |
| Codex #427 passes 3, 4 | `lab.meter_rows` ignores `life` / free_runs on the innermost pid alone / `proc_key` drops the sandbox / drops the start / the meter books no `peer_start` / `--seeds` defaults to 1,2,3 / UX-2274 accepts `recc_mode: warm` | two lifetimes on one dir, the first starved / box B's cc1 and box A's reused pid 5 / C2 peak, key cell / free_runs, c3, keys, cost span / charge row / plan seeds 7,9 / a warm topology | 1 / 1 / 2 / 4 / 1 / 1 / 1 failed |

Green under their mutation, each for a measured reason: the Popen pid written after Popen (A4: interpreter start
outlasts the write); registration after the manifest wait (F4: cgroup.kill of meter/ removes it); teardown not killing
the Popen pid first (v4.6 2: the ack is read inside the section); a timeout read as empty (A5: rmdir's EBUSY loop).

**Not run here.** acct (track B's); a kernel before 5.14; a real D state (the v1 freezer stands in); the DTLTO route
under SIGKILL (no clang); a GitHub runner (the wrapper and the `sudo -n` fallback unexercised; S1 unprinted).
