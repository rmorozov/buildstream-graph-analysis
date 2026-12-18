# UX-1860: a process that leaves by `_exit` writes no END, so a link outside a bga wrapper never closes

**Priority:** Medium | **Status:** 🟢 Done — declined on a measurement | **Depends on:** `UX-1740` | **Found by:** round 204 (`UX-1658`), 2026-12-05 (`tests/fixtures/dtlto_link/direct.trace`) | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — closed won't-fix on a measurement (Ruslan, 2026-12-07); the fix was reverted in `ec7fd04c8`

## Motivation

The hook's END is a destructor. lld leaves by `_exit` (`lld::exitLld`), so a link with no `bga-token` above it
(no wrapper, a jobserver off, a build that already runs DTLTO) has a START and no END: on
`tests/fixtures/dtlto_link/direct.trace` the link reads open, `work_process_count` 12 of 13 and serial owners all
backends. `UX-1658` closes it only where `bga-token` reaps it; `UX-1740` writes the opens window at `_exit` and
names this END out of its scope.

## Decomposition

surfaces: `tools/native_trace/hook.c` (an `_exit`/`_Exit` interposer, beside `UX-1740`'s)
guards: a direct `ld.lld` link; a vfork child that `_exit`s (its END is its own, not its parent's); a process whose
own END and a `bga-token` reap END both arrive
track: judgement — one interposer with `UX-1740`; after `PR 380`, which rewrites the hook's exit path

## Required Fix

A process that leaves by `_exit` or `_Exit` writes its END first, with its rusage, as the destructor does.

## Out of Scope

A process killed by a signal: only its reaper can see that (`UX-1658`).

## Acceptance Test

`direct.trace` re-recorded by `tests/fixtures/dtlto_link/capture.py`: the link is closed by its own END, the serial
owner, and peak 4. Mutation: the interposer's END removed (the link open, red).

## Decision

Architect, round 210 (2026-12-06), one identity for UX-1860/1861/1864/1865; revised the same day to absorb the breaker's `## Attacks` (rejections in Rejected).

```text
Route:     `_exit` (and `_Exit`, through it) tests g_trace_log first (leave_window's rule: an inert preload asks the kernel nothing), then is_mine(MARK_PROCESS, g_pid) with my_pidns() == g_first.pidns; past both it blocks every catchable signal (raw rt_sigprocmask) and writes the END the destructor writes, rusage plus `exit=<status&0xff>`, before leave_window and exit_group. Destructor and `_exit` share one `write_end` behind an atomic once flag. A reap END that follows is dropped by UX-1864's `_closes`.
           The tracer's outcomes block (`_ProcessOutcomes.add`, 8631) counts a status only from a spine record (record src `spine`), replacing UX-1863's reap-only exclusion, so no exit= the hook or the token writes (`_exit`, reap, self) reaches it.
Rejected:  the reaper alone (UX-1658): a direct link has no reaper; atexit/on_exit: `_exit` skips them; the spine: optional, off in a hook-only capture; an END from a vfork or fork child: it carries its parent's pid, or has no START (UX-1620); quick_exit, glibc daemon()'s parent and glibc-internal `_exit`: not interposable, out of scope.
           a reap END overriding the own END's exit_status: stream_records yields the record at its own END, so an override would hold every closed record until its reaper's line, and the spine-only outcomes rule already keeps it out of every count; a leading `\n` frame: UX-1610's (see UX-1864).
Files:     tools/native_trace/hook.c tools/bst_native_build_tracer.py tests/unit/test_a_process_that_leaves_by_exit_writes_its_end.py tests/unit/test_an_end_closes_only_the_process_it_names.py tests/unit/test_a_real_dtlto_capture_credits_its_backends_to_the_link.py tests/fixtures/dtlto_link/direct.trace
Size:      ~40 (hook ~35, tracer ~5; plus ~110 of test)
Guard:     A hooked program leaving by `_exit` or `_Exit` writes one END with exit=. Its vfork child's `_exit` writes none; nor does a CLONE_VM|CLONE_NEWPID child of a hooked pid 1. A destructor that runs after the hook's and calls `_exit` still gives one END. With BST_TRACE_LOG unset, `_exit` makes no getpid or /proc call (a seccomp probe). SIGTERM sent while a large opens window flushes: the record's exit= equals the reap END's.
           UX-1863's input with an `_exit` END in place of the reap END reads available False, unknown 2. The dtlto test's `run _exit` param reads (False, None, "3"): the own END closes it and the reap END is dropped. Re-recorded direct.trace: the link closed by its own END, the serial owner, peak 4.
Mutation:  the interposer's END call removed (the link open: red); the once flag removed (two ENDs: red); the outcomes rule back to reap-only (available True: red); the signal block removed (the SIGTERM probe's exit= differs: red). Retire `test_a_direct_ld_lld_with_no_reaper_stays_open_and_no_end_is_invented` into its flipped form; the first mutation reddens the survivor.
Class:     product
Invariant: One hook END per process; when a reap END is beside it, the tracer takes the first. The walk adds the `_exit` END and a signal between the flag's exchange and the write: the END is lost, then the reap END closes it, or the record stays open; never two closes. Residual, named: a handler on another thread that exits between the write and exit_group leaves an exit= the reaper's disagrees with; no count reads it.
Proof:     "Has this process left": its own `_exit` call, in a thread whose getpid() is g_pid, whose pid namespace is the constructor's, and whose WIPEONFORK mark is set: the mark page is private and zero in any fork child, and a vfork or CLONE_VM child sharing it fails the getpid or namespace check. "Is my END written": the once flag, exchanged only by a thread past those checks with its catchable signals blocked, in an image exec replaces.
Split:     After UX-1864 (both edit write_trace_line). Parallel with UX-1865. Before UX-1861 on the tracer: the self END relies on this outcomes rule.
Question:  none
```

Revision after breaker pass 1 (2026-12-06, head `aa79e9026`): the END says the process leaves, never how.

```text
Route:     The hook's END claims only that the process leaves: write_trace_line loses its status argument, and the `_exit` END writes no `exit=`. A status comes only from a writer that read it from the kernel: the reaper's waitid, the spine's exit-stop. With no status left to protect, block_signals goes from `_exit` and from the destructor (a blocked synchronous SIGSYS, SEGV, BUS, ILL, FPE or TRAP is forced fatal), and park() goes too: a loser yields until the winner's single write lands, then returns.
           One `owns_end()` gates both writers, in this order: g_trace_log set; prctl(PR_GET_SECCOMP) != 2, so a process under a filter writes no END and is left to its reaper; is_mine(MARK_PROCESS, g_pid); my_pidns() == g_first.pidns (the destructor gains the namespace check it lacked).
           The exec wrappers claim g_end NONE -> EXECING in write_opens_before_exec when is_mine, and exec_returned gives it back. write_end waits while EXECING, and an exec that finds an END already claimed parks, because the process is leaving. So an END is never written under an exec that then succeeds.
Rejected:  keep exit= and block only the asynchronous signals: a handler on another thread still ends the process with another status (finding 2), and only a wait reads the status the process left with; keep exit= and let a reap END override it: the stream yields the record at its own END, and holding it for a reaper breaks the open-only memory bound; skip the `_exit` END under a bga-token parent (BGA_TOKEN_GRANT): env is the child's to rewrite, its children inherit it, and a SIGKILLed reaper leaves no END at all.
           interpose prctl and seccomp to see a filter installed: libseccomp installs through syscall(), past any interposer; no END at `_exit` (base): the row's direct link stays open.
Files:     tools/native_trace/hook.c tools/bga_timeline.py tests/unit/test_a_process_that_leaves_by_exit_writes_its_end.py tests/unit/test_a_real_dtlto_capture_credits_its_backends_to_the_link.py tests/unit/test_an_end_closes_only_the_process_it_names.py tests/fixtures/dtlto_link/direct.trace tests/fixtures/dtlto_link/dtlto.trace tests/fixtures/dtlto_link/pin.trace tests/fixtures/dtlto_link/README.md
Size:      ~40 (hook ~38 written over ~25 removed, bga_timeline's docstring ~2; plus ~100 of test)
Guard:     A program with a seccomp filter on openat, RET_TRAP with a SIGSYS handler and RET_KILL_PROCESS, leaving by `_exit(3)` and by exit(3): rc 3 in all four, as on base, and no hook END. A multi-threaded `_exit(3)` under `bga-token run` whose idle thread takes SIGTERM after the END: the END carries no exit=, and the record's status is absent, never 3 against the kernel's signal:15. Thread A calls `_exit(7)` while main execv's /bin/sleep, 200 trials: each trial is one record (exec_chain 2 where the exec won, 1 where `_exit` won).
           The `run _exit` param reads (False, None, None). The re-recorded fixtures carry no exit= on a hook END. The timeline's docstring says a hook record has an exit_status only from a reaper.
Mutation:  restore block_signals (the TRAP probes rc 159: red); remove the PR_GET_SECCOMP check (the KILL probe rc 159: red); restore exit= on the `_exit` END (the SIGTERM probe reads 3 against signal:15: red); remove the exec claim (the race probe gives two records: red).
Class:     product
Invariant: One END per process, written only by the owner once it is committed to leave: no exec in flight, no filter. The walk adds an exec racing the `_exit` END (one record), a signal after the END's write (closed, no status) and a filtered process (no END: the reap closes it, or it stays open). Residual, named: a filter that traps or kills prctl or getpid themselves; a filter another thread installs (TSYNC) between the check and the write.
Proof:     "Has the process left": an `_exit` by the owner (getpid == g_pid, its pid namespace, the WIPEONFORK mark set) after it claimed g_end from NONE. No exec is in flight, because an exec claims the same word first, and one that finds it claimed parks; `_exit` never returns; any other thread can only end the process sooner, by a signal. All of this is the process's own word and its own task. "Is my status the kernel's": the hook writes none; a status is written only by the reaper, from waitid on its zombie, and by the spine, from its exit-stop, both the kernel's.
Split:     One track (hook.c: opus medium), then one capture.py re-record of all three arms on the host d523f2e75 used. No other open row writes hook.c.
Question:  An `_exit`ed lld under bga-token now carries no status: its own END closes the record before the reap END, which base used for "0". Accept it (UX-1863's outcomes block reads only the spine already), or file a row that attaches a matching reap END's status to the record its own END closed?
```

Revision after breaker pass 2 (2026-12-06, fix `9e09f31ac`, UX-1905): the hook records that `_exit` was called, and the file decides whether the process left.

```text
Route:     Nothing in-process owns "the process is leaving": handlers, exec, other threads and filters all intervene after any check. So the exit path neither waits, nor blocks, nor asks the kernel anything the destructor does not already ask. On the reverted hook (92dbc0790), `_exit`/`_Exit` and the destructor call one `write_end()`: a single lock-free compare-exchange of a once flag, by an is_mine(MARK_PROCESS, g_pid) thread. The winner writes the END (rusage, no exit=, no status) in its one write(). A loser returns at once: no spin, no park, no exec claim, no signal mask, no prctl, no pid-namespace check. Whatever a race costs is a lost END, left to the reaper or left open, exactly as on base.
           Finality is read from the file, by the tracer. A hook END followed, on its key, by a START carrying the same start= was not the exit (an exec outlived it). stream_records keeps the last closed start per key, beside the key it already keeps, and counts such a START in counts["end_superseded"]: two records with one start, named and counted, never merged by guess.
Rejected:  bounded waits (a timeout on the loser or the exec claim): any wait is a hang or a changed status traded for an END, and a bound is a threshold fitted to the probes; prctl(PR_GET_SECCOMP), or a Seccomp read in the constructor: the first is a new syscall a filter may kill (pass 2), and the second sees only a filter inherited across exec, under which openat already refused the START; the pid-namespace check: it dropped `unshare -mpf --mount-proc sh -c 'exit 3'`'s END, for a reasoned CLONE_VM|CLONE_NEWPID pid-1 case.
           The parent's wait interposed in the hook (WNOWAIT peek, read start, write a reap END, reap): kernel truth, but it rewrites every make's and shell's SIGCHLD loop (pid -1, WNOHANG, WSTOPPED, __WALL, handler-time waits, glibc-internal waits past the PLT), a surface with no end. Holding an `_exit`-closed record until its key's next event: the stream would hold every such record to the end of the trace.
Files:     tools/native_trace/hook.c tools/bst_native_build_tracer.py tools/bga_timeline.py tests/unit/test_a_process_that_leaves_by_exit_writes_its_end.py tests/unit/test_an_end_closes_only_the_process_it_names.py tests/unit/test_a_real_dtlto_capture_credits_its_backends_to_the_link.py tests/fixtures/dtlto_link/direct.trace tests/fixtures/dtlto_link/dtlto.trace tests/fixtures/dtlto_link/pin.trace tests/fixtures/dtlto_link/README.md
Size:      ~25 (hook ~14: the flag, write_end, `_exit`'s call, the destructor through it; tracer ~10; timeline docstring ~1; plus ~140 of test)
Guard:     Every pass-1 and pass-2 probe, each under a 10 s timeout, reads as base or closes: a handler that calls `_exit`/exit during the END write (1500-trial storm, regular file): no hang. A handler that execs after the END: no hang. An exec stalled in the kernel while another thread exits: exits. siglongjmp out of exec, then exit: exits. `unshare -mpf --mount-proc sh -c 'exit 3'`: closed, rc 3. RET_KILL on prctl: rc 3. RET_TRAP on openat, by `_exit` and by exit: rc 3.
           Multi-threaded `_exit(3)` with SIGTERM after the END: closed, no status. `_exit(7)` racing execv, 200 trials: one record, or two with one start and end_superseded 1, never two unflagged. A direct `_exit` writes one END; a vfork child's writes none. Re-recorded direct.trace: the link closed by its own END, the serial owner, peak 4.
Mutation:  a loser that waits for the winner's write (the storm hangs: red); the once flag removed (two ENDs: red); exit= restored (the SIGTERM probe reads 3 against signal:15: red); end_superseded never counted (the race probe's split goes unflagged: red).
Class:     product
Invariant: The exit path holds no wait, no blocked signal and no syscall the destructor does not make; a process writes at most one hook END; an END superseded by a same-start START is counted, never silent. The walk (test_an_end_closes_only_the_process_it_names.py) adds an exec after an `_exit` END (end_superseded), a lost END (the reap closes it, or it stays open) and a duplicate `_exit` from a handler (one END). Residual, named: a filter installed after exec that kills openat or write turns `_exit`'s rc into 159, as base's destructor already does on exit(); a CLONE_VM|CLONE_NEWPID child of a hooked pid 1 writes its parent's END.
Proof:     "Has the process left": not decided in-process. The END line, one write() to an O_APPEND file, is immutable once written and says only that the owner entered `_exit` at ts. That the process left is read from lines no thread can change after the fact: no later START of the same pid and start on its key (only the same process, after an exec, can write one), a reap END the kernel's waitid backs, or a START of the same pid with another start (the pid was freed, so its holder was reaped). "Is my END the only one": the once flag, compare-exchanged by an is_mine thread and never waited on. "Is my status the kernel's": the hook writes none.
Split:     One track (hook.c: opus medium) on the reverted hook, with the tracer's end_superseded in the same commit; then one capture.py re-record of all three arms.
Question:  Is an unwrapped link a configuration bga must measure (jobserver off, or a build that runs its own DTLTO)? If yes, this route: ~25 lines, every pass-2 hang closed by construction. If no, close UX-1860 as won't-fix: the reaper (UX-1658) closes every wrapped link with kernel truth.
```

## Attacks

Breaker design pass, 2026-12-06 (probes in /tmp/claude-0/ux1904-design/; R = reproduced, r = reasoned).

- **High, R** — an `_exit` END's `exit=` reaches `_ProcessOutcomes.add` (tracer 8631), which excludes only `src=reap`: UX-1863's input with the reap END swapped for an `_exit` END reads `available True, exited_zero 1`. Files gain the tracer. Guard: that input reads available False, unknown 2; mutation: the exclusion removed.
- **Medium, r** — a signal between the END's write and `exit_group` (a SIGTERM the token forwards, a handler's `exit(1)` or `siglongjmp`) makes the written `exit=` false. Route: block catchable signals before the once flag; a reap END for the same identity overrides `exit_status`. Guard: SIGTERM while a large opens window flushes; the record's `exit=` equals the reap END's.
- **Low, R** — ENOSPC short write glues the next line on (4 KiB tmpfs: 96 of 97 bytes, no newline). Frame lines with a leading `\n`, as `ledger_row` does.
- **Low, r** — `is_mine` ignores the pid namespace: a `CLONE_VM|CLONE_NEWPID` child of a hooked pid 1 passes it. Also check `my_pidns() == g_first.pidns`.
- **Low, r** — with `BST_TRACE_LOG` unset the `_exit` path tests `g_trace_log` before `is_mine`'s getpid (hook.c 1192's rule).
- **Low** — `quick_exit`, glibc `daemon()`'s parent and internal `_exit` bypass the interposer: Out of Scope.

## Round 210 attempt, taken out

Landed and reverted in round 210 (ec7fd04c8): breaker pass 2 found four hangs at exit, so under `UX-1905` the row went back to the architect; the third Decision block is the route if Ruslan wants unwrapped links measured. The readings below are of the reverted code.

**Gap measured** (`bash gap.sh`: the base `5da887cea` hook and this one, each preloaded into `python3 -c 'import os; os._exit(3)'`, the log through `load_records`):

```text
base.so, python3 -c 'os._exit(3)': START
   record open True exit_status None
hook.so, python3 -c 'os._exit(3)': START END exit=3
   record open False exit_status 3
```

**Close measured** (`python3 -m pytest -n 2 -q` on the three guard files):

```text
2 workers [356 items]
======================== 354 passed, 2 skipped in 3.86s ========================
```

`direct.trace` is not re-recorded here (the session's one re-record after `UX-1861`): `test_a_direct_ld_lld_with_no_reaper_stays_open_and_no_end_is_invented` still reads the old capture and flips with it.

**Mutation table** (`mutate.py`, the three guard files at `-n 2`, each reverted from its copy):

| mutation | reddened | run |
|---|---|---|
| `_exit`'s `write_end` call removed | `[exit]`, `[Exit]`, the SIGTERM probe, the dtlto `run _exit` param | 4 failed, 350 passed |
| once flag removed | a destructor after the hook's that calls `_exit` gives one END | 1 failed, 353 passed |
| review fix, flag claimed unconditionally | the one-END test, both two-thread probes | 3 failed, 353 passed |
| review fix, the loser of an `_exit` returns instead of parking | `threads` and `race` (200 runs each: zero runs with no END or an exit= the parent did not reap) | 2 failed, 354 passed |
| review fix, the loser returns at once | `threads` and `race` | 2 failed, 354 passed |
| outcomes back to reap-only | `test_a_hook_exit_status_from_an_exit_end_never_reaches_the_outcomes_block`, the seeded walk | 301 failed, 53 passed |
| signal block removed | the SIGTERM probe (3 of 3 runs) | 1 failed, 353 passed |
| pid namespace check removed | the CLONE_VM\|CLONE_NEWPID child of a hooked pid 1 | 1 failed, 353 passed |
| `g_trace_log` tested after `is_mine` | the seccomp probe (inert `_exit` killed by SIGSYS) | 1 failed, 353 passed |
| `is_mine`'s getpid check removed | the vfork child's `_exit` | 1 failed, 353 passed |


Re-recorded (round 210, `capture.py`, the measure by `load_records` + `compute_per_element_parallelism`): `direct.trace` 14 records, 0 open, the link closed by its own END (exit "0", no `end_source`), serial owner `ld.lld --thinlto-distributor`, peak 4 (was: link open); `dtlto.trace` 29 records, 0 open, owner the link, peak 4; `test_a_direct_ld_lld_with_no_reaper_is_closed_by_its_own_exit_end_and_owns_the_serial_time` reads the flip, red on the old `direct.trace` (`(True, None, None)`).

**Review fix after breaker pass 1** (the Revision's route; `bash gap.sh`: the breaker's `sc`/`sc_exit`, `mt` and `ex`
probes, each preloaded with the `aa79e9026` hook and this one; strace holds `exit_group` 2 s):

```text
head sc/sc_exit trap,kill (_exit(3), exit(3)): rc=159 x4      fix: rc=3 x4, no END
head mt SIGTERM after END: rc=143 END=exit=3                  fix: rc=143 END with no exit=
head ex exec race: rc=0 records=[('ex', 1), ('sleep', 1)]     fix: rc=7 records=[('ex', 1)]
```

Re-recorded (`capture.py`, all three arms): `dtlto` 29 records, `pin` 13, `direct` 14, 0 open, every link closed by
its own END with no status, no hook END carries `exit=`; peaks 4, 1, 4. The three guard files: 366 passed, 2 skipped.

| mutation (`run_mut.sh`, the three guard files at `-n 2`, restored from the copy) | reddened | run |
|---|---|---|
| `exit=` restored on the `_exit` END | `[exit]`, `[Exit]`, the SIGTERM probe (3 against `signal:15`), both two-thread probes, `run _exit` | 6 failed, 360 passed |
| PR_GET_SECCOMP check removed | the KILL probes, `_exit` and exit() | 2 failed, 364 passed |
| block_signals restored in `_exit` and the check removed | the TRAP `_exit` probe besides | 3 failed, 363 passed |
| block_signals restored in `_exit` alone | none: `owns_end` refuses every filtered process first | 366 passed |
| the exec claim (and its park) removed | the exec race, 117 of 200 runs two records | 1 failed, 365 passed |
| the once flag removed | the late destructor, both two-thread probes, the exec race | 4 failed, 362 passed |
| `_exit`'s END removed | `[exit]`, `[Exit]`, the SIGTERM probe, both two-thread probes, `run _exit`, the inert probe's control | 7 failed, 359 passed |

## Outcome

Closed won't-fix (Ruslan, 2026-12-07 05:37Z): the gap moves no reading, and every route that closes it puts a wait
or a block on the exit path. The architect's third Decision is the route if unwrapped links ever need it.

Gap measured — jobserver-off captures, zstd 1.5.6 `make -j4 zstd`, hook preloaded as
`tests/fixtures/dtlto_link/capture.py` does, summary by `load_records` + `compute_per_element_parallelism`
(`/mnt/project-files/ux-1860-2026-12-07/run.sh`, `summ.py`):

| capture | records | open | open by binary | serial owner | work | peak |
|---|---|---|---|---|---|---|
| clang 22.1.8 -flto=thin, lld, dash sh | 223 | 52 | sh 42/42, ld.lld 10/10 | clang link driver | 62 | 4 |
| same, `make SHELL=/bin/bash` | 214 | 10 | ld.lld 10/10 | same | 62 | 4 |
| gcc 13 -flto=4, ld.bfd, make 4.3 | 527 | 66 | sh 66/66 | collect2 | 189 | 6 |
| gcc 13 -O2, no LTO | 327 | 41 | sh 41/41 | cc1 | 129 | 4 |

Only dash and ld.lld leave by `_exit`. Closing every open record moves owner and peak nowhere; work moves only on
clang, 62 -> 72 (the 10 ld.lld, 9 of them configure probes). It bites only where ld.lld runs with no closed driver
above it: the DTLTO `direct` arm.

Design pass on revision 3 (breaker, 2026-12-07): 0 new Highs, 4 new Mediums, none of which a mutation can clear:

- an END can close a record the process keeps running in (exec's SIGKILL cuts the END; 84/800 at a 6000-byte argv);
- a stalled log write (full FIFO, stalled NFS/FUSE) blocks an exit base made at once, and every dash exit takes it;
- a thread's `_exit(3)` racing main's `exit(0)`: base rc 3 in 987/1000, design rc 0 with no END in 976/1000;
- `end_superseded` reaches no reader.

Close measured: none — no code ships. The mutation tables of the reverted attempt are in the section above.

