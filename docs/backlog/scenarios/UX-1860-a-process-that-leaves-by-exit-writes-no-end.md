# UX-1860: a process that leaves by `_exit` writes no END, so a link outside a bga wrapper never closes

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1740` | **Found by:** round 204 (`UX-1658`), 2026-12-05 (`tests/fixtures/dtlto_link/direct.trace`) | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** test_a_process_that_leaves_by_exit_writes_its_end.py

## Motivation

> **Reopened by Ruslan (2026-12-21, round 238), on UX-2371's reading.** The 2026-12-07 close judged owner, peak and
> work; the gap moves CPU. dash leaves by `_exit`, so no dash process carries rusage: on `13-mixed-graph` each narrow
> element has 83 of 238 processes unmeasured (`cpu_time.coverage` 0.65), its `sh generate.sh` 1.1-1.2 s each, and on
> CodSpeed x64 (run 50503098503) `sh` was 13.2 s at 2 builders and 33.2 s at 8, none of it in `binary_cost`.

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

A process alone at `_exit` or `_Exit` (one live thread in its group) writes its END first, with its rusage, as the
destructor does, so a dash shell's CPU reaches `binary_cost`.

## Out of Scope

A process killed by a signal: only its reaper can see that (`UX-1658`). A multi-threaded `_exit`er (ld.lld after
parallel work): it stays to its reaper; its CPU wants a reaper-side row.

## Acceptance Test

A hooked `dash -c` CPU-bound loop under `BST_TRACE_ELEMENT`: its record closes with `cpu_us`, and `binary_cost`
counts it (`UX-2371`'s Acceptance Test). Mutation: `write_end` removed from `_exit` (binary_cost unavailable, red).

## Decision

Revision 4a (2026-12-21, after the design pass, 0 Highs): the track takes the four fixes in `## Attacks` - a
`__thread` re-entry flag, the END line in a static buffer, `alone()` skipped once a `pthread_create` was seen, and
`alone()` comparing stat's start time with the constructor's - plus the joined fixture's poll. Size ~40.

Revision 4 (2026-12-21, round 238, reopened on UX-2371): a process alone at `_exit` writes its END with its rusage; any other is left to its reaper. Revisions 1-3 follow for the record.

```text
Route:     `_exit` (and `_Exit`, through it) tests g_trace_log, then is_mine(MARK_PROCESS, g_pid), then alone(): read_proc("/proc/self/stat"), its pid field == g_pid and field 20 (num_threads) == 1. Only past all three does it call write_end(), then leave_window and exit_group. The destructor calls write_end() too. write_end is one __atomic_exchange of g_end_taken; a loser returns at once. The END is the destructor's line: rusage, no exit=. The tracer is unchanged.
Rejected:  revision 3 (every `_exit`er, end_superseded): Mediums 1, 3 and 4 were measured against it. An interposed pthread_create flag ("never had a second thread"): glibc creates threads past the PLT (SIGEV_THREAD timers, mq_notify, aio, getaddrinfo_a), and raw clone3 bypasses it too; it would also refuse a process whose threads were all joined. A signal mask, or a bound or timeout on the write: a new syscall plus forced-fatal synchronous signals (pass 1), and any wait is a fitted threshold.
           prctl(PR_GET_SECCOMP) or /proc/self/status's Seccomp line: a new syscall, or mode 2 in every Docker process, which would drop every END in a container. The reaper carrying rusage for multi-threaded `_exit`ers (waitid's rusage under WNOWAIT): the right home for lld's CPU, but token.c, so a row of its own.
Files:     tools/native_trace/hook.c tests/unit/test_a_process_that_leaves_by_exit_writes_its_end.py tests/unit/test_an_end_closes_only_the_process_it_names.py tests/unit/test_a_wrapper_that_execs_bga_token_is_closed_by_it.py tests/unit/test_a_real_dtlto_capture_credits_its_backends_to_the_link.py
Size:      ~28 (hook: alone ~12, write_end ~6, the gate ~3, the destructor through it 1, docstring lines changed, never grown; plus ~190 of test)
Guard:     A hooked `dash -c` 1.5M-iteration loop with BST_TRACE_ELEMENT=e.bst, ending `exit 3`: rc 3, the record closed, cpu_us 1182650 (utime+stime), and binary_cost[e.bst] available with dash at that cpu_us (base: open, "no CPU time was measured"). Python's os._exit(3) and `_Exit` each write one END.
           A live SIGEV_THREAD timer, then `_exit`: no END. A thread joined, then `_exit`: one END. A thread's `_exit(3)` racing main's exit(0), 2000 trials: never a hook END from the thread. A thread's execv (6000-byte argv) racing main's `_exit`, 800 trials: never an END followed by a START with the same start. A vfork child's `_exit`: no END.
           A CLONE_VM|CLONE_NEWPID child of a hooked pid 1: the END comes at the parent's exit, not the child's. A SIGUSR1 storm on a handler that `_exit(4)`s, 1500 trials: no hang under 10 s, at most one END per pid. The log unset, a filter with KILL on getpid or openat, then `_exit`: rc 3. TRAP or ERRNO on openat with the log set: rc 3. `unshare -mpf --mount-proc sh -c 'exit 3'`: rc 3, closed.
           Three tests flip: the relay's wrapper reads (False, 2, None); "token run with no hook" reads [None], the child's own END; the dtlto `run _exit` param reads (False, None, None).
Mutation:  alone() returns 1 (exec race: END-then-START in 18 of 800; timer: an END; red). The stat pid check removed (CLONE_NEWPID: END 0.0002 s after START, at the child's exit; red). The once flag removed (storm: 52 of 1500 pids with two ENDs; red). g_trace_log tested after is_mine (log unset, KILL on getpid: rc 159; red). write_end removed from `_exit` (the dash binary_cost: unavailable; red).
Class:     product
Invariant: At most one hook END per image, by the owner, and an `_exit` END only when no other thread of its group lives. The exit path holds no wait, no mask and no syscall number the constructor or destructor does not already make. Live seeded walk in the new test (0-3 threads spawned, joined or left; a timer; a handler that `_exit`s, execs or neither; a storm; `_exit`/`_Exit`/exit): at most one END per image, an END only where the harness had no live thread, rc in the program's legal set, no hang.
           The tracer walk gains end_then_exec, a handler's exec after the END, as base's destructor already allows: it lands in its own record. 300 seeds pass once its oracle reads "the first END after the first surviving START" (80 of 300 fail the old oracle, which a dropped START misleads). Residual, named: a filter the program installs after START that kills getpid, openat or read turns `_exit`'s rc into 159, as base's destructor already does on exit().
Proof:     "Is another thread alive at my `_exit`": the kernel's num_threads in /proc/self/stat, read by the calling thread. With the count at 1 the only thread that could raise it is the caller itself, which is inside `_exit` (only its own handler could). So no thread exists to exec (de_thread's SIGKILL needs one), to exit_group with another status, or to race the END: Mediums 1 and 3 are gone. glibc-internal threads are tasks in the group, so they are counted (timer probe). The pid field == g_pid refuses a foreign /proc and a CLONE_VM|CLONE_NEWPID child. openat, read and close on this path with these flags are what the constructor's read_start already made; getpid is is_mine's.
           "Is my END the only one": g_end_taken, exchanged only by the owner past these checks, never waited on, reset by exec. "Has the process left": not claimed. A later same-start START can only come from the process's own handler (the window base's destructor already has), and the tracer lands it as its own record; there is no end_superseded and no reader is needed (Medium 4). "Does a stalled log block an exit base made at once" (Medium 2): parity, no bound needed. The END is the same open+write this process's START made to the same log, and the same one bash's destructor makes; a FIFO with no reader holds base's dash and bash alike at START (rc 124).
Split:     One track: hook.c plus the tests, `opus` at `medium` (hook.c is in CONCURRENT, Size > 20). The breaker's design pass on this block comes first. UX-2371 closes on its Acceptance Test; its buildbox-fuse half (CPU outside every element, no `_exit` involved) stays open. The Outcome re-reads 13-mixed-graph's cpu_time.coverage (0.65).
Question:  Revision 2's question, still open. A single-threaded `_exit`er under bga-token now closes on its own END, so the reap's exit= is dropped and bga_timeline marks no failed slice when it exited nonzero. Accept (the outcomes block reads only the spine), or file a row that attaches a matching reap status?
```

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

Breaker design pass on Revision 4, 2026-12-21 (probes in /tmp/claude-0/.../scratchpad/breaker/, uid 65534; R = reproduced, r = reasoned). 0 new Highs; December's Mediums 1 and 4 gone, 3 smaller, 2 kept as bash parity.

- **Medium, R** — a seccomp TRAP on `openat` or `read` whose SIGSYS handler calls `_exit(4)` dies by SIGSYS: `_exit` re-runs `alone()` inside the handler with SIGSYS blocked (`sc2`: base rc 3/4, Rev 4 rc 159 x4; `exit()` too, via the destructor's open). Fix: a `__thread` re-entry flag set after `is_mine`, before `alone()`, and in the destructor before `write_end`. Guard: all four rc 4; mutation: the flag removed (159). Residual beside KILL: `_exit(3)` reads 4 where base read 3.
- **Medium, R** — on an `SA_ONSTACK` alternate stack the 8 KiB line and the 1 KiB stat buffer overflow it (`altm`: base rc 5 at 4-32 KiB; Rev 4 rc 139 at 4-14 KiB, 8192 is legacy SIGSTKSZ). Fix: the END line in a static buffer only the once-flag winner uses. Guard: `altm 8192` rc 5, one END; mutation: the line back on the stack (139). Residual: 4-6 KiB stacks still 139.
- **Medium, R** — December's Medium 3 is smaller, not gone: a thread's `_exit(3)` racing main's `exit(0)` keeps rc 3 in 17-41 of 1000 against base's 105-170 (the /proc read on a path that writes no END). Fix: once a `pthread_create` was seen through the PLT, skip `alone()` (only refuses more; lld never pays the read). Named residual for glibc-internal threads.
- **Medium, R** — "a thread joined, then `_exit`: one END" is flaky: `pthread_join` returns at tid clear, before num_threads drops (1957-1988 of 2000). Guard: the fixture polls `/proc/self/stat` to num_threads 1 before `_exit`.
- **Low, R** — a `CLONE_VM|CLONE_NEWPID|CLONE_NEWNS` child with its own /proc reads pid 1 == g_pid, writes the parent's END and takes the once flag (`vmns2`). Fix: `alone()` also compares stat field 22 with the constructor's raw start. Mutation: the comparison dropped (END at the child's exit).

Breaker code pass and verifier pair on `409ea1bf7`, 2026-12-21 (probes under scratchpad/breaker2/ and p/, uid 65534). 0 new Highs.

- **Medium, R** — a `CLONE_VM|CLONE_NEWPID|CLONE_NEWNS` child of a hooked pid 1, cloned in the parent's start tick, passes `alone()` (pid 1, start equal at 100 Hz), writes the parent's END early and spends `t_exiting` and the once flag: 153/200 early (base 0/200), on `exit()` too (88/100). The guard slept 30 ms before `clone`, so it left the failing input out. Fix: `alone()` also tests `my_pidns() == g_first.pidns`; the same fix closes a `HOOK_PID_ONLY` fork child's second END for pid 1 (77/100).
- **Low, R** — the once flag had no guard (its removal left 62/62 green): `t_exiting` covers same-thread re-entry; a thread that `exit()`s and is then `pthread_exit()`ed by a later destructor reaches a second writer (2 ENDs 10/10 without the flag).
- **Low, R** — residuals the Decision understated: SA_ONSTACK stacks of 4-7 KiB die SIGSEGV (base rc 5); a post-START KILL filter on any of getpid, openat, read, close, getppid, getrusage or write, or a TRAP on openat with no handler, gives rc 159 (base 3), as `exit()` already does; `ulimit -f 0` gives SIGXFSZ (153), as bash already does; a FIFO log whose reader leaves after START holds dash in `open`, as bash already is; a handler that exits during `_exit`'s gate, or `siglongjmp`s out of it, loses the END (8/200, 11/200), never doubles it.
- **Low, r** — the `pthread_create` wrapper failed thread creation when `dlsym(RTLD_NEXT)` found none (glibc < 2.34, libpthread dlopen'd `RTLD_LOCAL`).
- **Low, R** — guard strength: the exec race at 60 trials catches `alone()` returning 1 in ~3% of runs, and the thread race cannot tell which thread wrote its END.

Breaker pass on the review fix `c79cef166`, 2026-12-21 (probes under scratchpad/breaker3/). 0 new Highs.

- **Medium, R** — a post-START KILL filter on `newfstatat` killed `_exit(3)` (rc 159; base and `exit()` rc 3): `alone()`'s `my_pidns()` is a syscall neither destructor makes with opens off. Fix: `my_pidns()` only for a hooked pid 1, the one pid a fresh namespace's child can share; this also stops a pidns unread at START from refusing every END.
- **Medium, R, accepted** — an async handler that leaves `_exit` while its gate or `write_end` runs (`exit(4)`, `siglongjmp`) holds `t_exiting` and the once flag, so its own exit writes no END (rc 4 without an END in 535 of 3000; base 0) and rc 4 rises 407 -> 1022 of 3000. Lost, never doubled or false: the record is left to its reaper, as every dash END was on base.
- **Low, R** — a `CLONE_VM|CLONE_NEWPID` child of pid 1 still inside `alone()` holds the shared `t_exiting`, so the parent's `exit()` skips its END (3/3 with the child's open delayed 300 ms).
- **Low, r** — on glibc < 2.34 a weak `pthread_create` reference in a process with no libpthread binds to the hook's definition (a `&pthread_create != NULL` test takes the threaded path and gets EAGAIN); no user found.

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

Reopened and fixed in round 238 (Ruslan, 2026-12-21, on `UX-2371`): a process alone at `_exit` writes its END with
its rusage. December's close (won't-fix 2026-12-07: owner, peak and work unmoved) is in git history at `db1c3516c`.

**Gap measured** — `13-mixed-graph`, `bga capture run --jobserver off . cap.json -- bst --builders 2 build
narrow-NN.bst ...` on this container, base hook (`94a61aaa9`) against this one (`BGA_HOOK=source`), with a /proc
sampler beside it (cmdline, parent chain):

| hook | element | measured / unmeasured | coverage | `sh` in `binary_cost` | sampled `sh generate.sh` |
|---|---|---|---|---|---|
| base | narrow-01 | 155 / 83 | 0.65 | absent | 1.13 s |
| base | narrow-02 | 155 / 83 | 0.65 | absent | 1.11 s |
| this | narrow-11 | 238 / 0 | 1.0 | 83 runs, 1.13 s | 0.96 s |
| this | narrow-12 | 238 / 0 | 1.0 | 83 runs, 1.38 s | 1.20 s |

The sampler polls at 0.1 s, so it is a lower bound. Cause read: a preloaded destructor fires under bash, never
under dash, which leaves by `_exit`.

**Close measured** — `python3 -m pytest -n 2 -q tests/unit/test_a_process_that_leaves_by_exit_writes_its_end.py`:
69 passed. The four Decision files plus the hook neighbours: 3119 passed, 2 skipped; the wheel and prebuilt tests:
69 passed. The opus verifier's real `bga capture run` of a dash 1.5M loop under bwrap: `binary_cost.e.bst`
available, dash `cpu_us` 1098591, coverage 1.0.

**Mutation table** (`mutate.py`, the four Decision files, each restored from its copy):

| mutation | reddened | run |
|---|---|---|
| `alone()` returns 1 | timer, thread `_exit`, pid-namespace x4, foreign /proc, walk seeds | 14 failed, 414 passed |
| stat pid check removed | foreign /proc | 1 failed |
| pid-namespace comparison dropped | own-proc, own-proc vfork, fork own-proc `HOOK_PID_ONLY` | 3 failed |
| its `g_pid == 1` gate removed | KILL on newfstatat after START (rc 159) | 1 failed |
| once flag removed | the `exit()`-then-`pthread_exit` probe | 1 failed |
| `g_trace_log` tested after `is_mine` | log unset, KILL on getpid (rc 159) | 1 failed |
| `write_end` removed from `_exit` | dash `binary_cost`, lone `_exit`s, vfork, altm, pid-ns, newfstatat, the three flips | 19 failed |
| `t_exiting` removed | SIGSYS handler x4 (rc 159) | 4 failed |
| END line back on the stack | altm 8192 (rc 139) | 1 failed |
| `pthread_create` flag removed | joined through the PLT, the fallback probe | 2 failed |
| libpthread fallback removed | the fallback probe (creation refused) | 1 failed |
| re-entry reset on refusal removed | pid-ns host-proc, own-proc, vfork | 3 failed |
| walk oracle back to "first END" | tracer walk | 80 of 300 seeds |

**Deviation** — `tools/native_trace/prebuilt.py` gained `dlopen` in `COMPAT_SAFE` and `MUSL_SYMBOLS`, outside the
Files line, for the `pthread_create` fallback (thread creation must not fail where base succeeded). The design's
start-time comparison was dropped: the pid-namespace check, made for a hooked pid 1 only, covers every case it did.
The Question is answered by the default the session took: an `_exit`er under `bga-token` closes on its own END and
its reap `exit=` is dropped (nothing counts it). Residuals named in `## Attacks`: 4-7 KiB alternate stacks, post-START
KILL filters on the exit path's seven syscalls, SIGXFSZ, a FIFO whose reader leaves, lost ENDs under a handler.
A multi-threaded `_exit`er (ld.lld) stays to its reaper.
