# UX-2220: a dead bst's refund waits for its own-session sandboxes

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2213 | **Found by:** breaker on the MVP merged head a75507c63, 2026-12-15 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_dead_bsts_refund_waits_for_its_sandboxes.py, tests/unit/test_the_patched_scheduler_holds_one_token_per_job.py, tests/unit/test_the_bst_patch_refuses_moved_code.py

## Motivation

`kill -9` of bst's pid alone, an OOM kill or a C-extension crash runs no `kill_proc`, so the audit refunds bst's
tokens while its own-session sandboxes keep building: 6 recipe jobs at ceiling 4, final `balanced false`
(`mkkill.sh ... KILL 2.0`, real 2.8.2 `_run_buildbox`, reproduced twice). `UX-2210`'s Invariant names it as an
exception beside bga's `killpg`; this row closes all three.

## Decomposition

surfaces: the tracer's process setup, the PoolController's leak audit
guards: a bst SIGKILLed with sandboxes running refunds only after the last one exits
gap: the refund is keyed on bst's pid, not on its descendants
track: judgement: bga as `PR_SET_CHILD_SUBREAPER` holding the refund until reparented orphans exit, or a cgroup

## Required Fix

Hold a dead bst's refund until its own-session descendants are gone; then drop the exceptions from `UX-2210`'s
Invariant.

## Out of Scope

A sandbox that escapes bga's process tree (remote execution).

## Acceptance Test

bst `kill -9`'d 2 s into a run of 8 makes on the vault: recipe concurrency stays <= ceiling and the final row is
balanced (container).

## Decision

v2 (round 224, lane P), answering breaker pass 1 and the coordinator's clean-exit question. Read from `UX-2210`
v2.1, the tracer's launch (`run_wrapped`, the plain `Popen` path), `controller.py`'s audit and final row,
`audit.py`'s liveness, and pip BuildStream 2.8.2 (`_sandboxbuildboxrun.py:188-260`, `casdprocessmanager.py:150-160`).
Probes in `/tmp/claude-0/r224-arch/` (`keeper3.py`, `drive*.py`, stand-ins: no buildbox in the container).

```text
Revised:   v1 -> v2. Each hold_scheduler adds a latch, terminal once drained or never, and a bst-scheduler refund
           needs every latch so far: a later hold can delay a refund, never advance it; walk arm: bst restarted
           between bst1's reap and D1 (1). The guard pins >= 2 recipes of >= 3 s left in each make at the kill and
           reads the first bst-scheduler `leaked` row's t >= the last recipe's end (2). --bst-patch is refused, and
           the keeper exits 2 before forking, when readlink(/proc/self) != getpid() (3). Each signal's OSError is
           skipped per target, a round's error is one stderr line and the drain goes on, the D write swallows
           OSError; the give-up case is built from a TERM-proof child with the KILL step moved past the give-up,
           not from EPERM (4). bst's argv rides in env BGA_KEEPER_ARGV, popped before the spawn: pgrep -f no longer
           matches the keeper (5). SIGCONT after each TERM; each process is TERMed once (6). A clean exit ends
           nothing: bst writes C after cli() returned holding no token, and the keeper then writes D at once (the
           coordinator's question, taken). casd (comm buildbox-casd) is TERMed after every other child is gone, or
           at the KILL step (the suspect, ordered).
Route:     a keeper process, tools/jobserver/keeper.py on bga's interpreter (-I, stdlib only), is the patched launch's
           outermost argv: [python, -I, keeper.py, <D fd>], its child's argv from env BGA_KEEPER_ARGV (JSON, popped).
           It refuses (exit 2, one line) unless readlink(/proc/self) == getpid(), sets PR_SET_CHILD_SUBREAPER,
           makes a second pipe C (write end passed to the child, fd and dev:ino in env BGA_KEEPER_CLEAN), and starts
           the child (bst_patch.py's argv, or the inhibitor around it) with start_new_session and an empty signal
           mask (preexec_fn: the keeper is single-threaded). Signals INT TERM HUP USR1 CHLD stay blocked; one loop of
           signal.sigtimedwait(0.05 s): INT/TERM/HUP forwarded to the child's group, USR1 SIGKILLs it, both only
           while the child is unreaped; CHLD reaps with waitpid(-1, WNOHANG|__WALL). At the child's reap:
           clean = it exited by code and C holds b"C" -> write D, exit, end nothing (a daemon lives on as today).
           Otherwise (a signal, os._exit, a crash, tokens still held, or no C) the abnormal path: every child but
           buildbox-casd gets SIGTERM then SIGCONT, to its group (never the keeper's) and its pid, once; casd once no
           other child is left; SIGKILL to all at +15 s, each round; D when waitpid answers ECHILD; at +45 s exit
           without D. Children are read from /proc/*/stat ppid (/proc/*/task/*/children is absent here). An
           OSError per target is skipped; any error in a round is a stderr line and the loop goes on; the D write
           swallows OSError (EPIPE: bga gone). Exits as its child did (code, or the signal re-raised, RLIMIT_CORE 0).
           bst_patch.py: main() keeps cli()'s SystemExit, and when bst_scheduler.idle() (every TokenResources'
           held and kept 0) writes one C to the fd whose dev:ino BGA_KEEPER_CLEAN names, then re-raises; it marks
           that fd non-inheritable and pops the env first. controller.py: hold_scheduler(fd) appends a latch
           (pending); _drained() reads each pending one non-blocking: b"D" -> drained, b"" -> never, EAGAIN or
           OSError -> pending; drained and never are terminal; the gate is open only when every latch is drained.
           audit_leaks reads the gate after _gone_holders returns, past its second refresh, and skips a
           bst-scheduler group unless it is open; _write_final's _judged_at_read(holders,
           withheld) books such a key alive and unvouched: balanced null, `unknown` _UNVOUCHED. lifecycle.py:
           Pool.hold_scheduler passes it on, _close_fds closes the fds. bst_run_wrapped.py: run_wrapped wraps the
           launch in keeper.spawn_argv(launch, fd) after the inhibitor, pass_fds=(fd,), closes fd after Popen;
           shutdown_build_group's last step sends getattr(proc, "kill_signal", SIGKILL), SIGUSR1 for a keeper. Tracer:
           bst_patch_refusal adds the own-/proc test; the pipe is made and its read end given to
           pool.hold_scheduler before the spawn; both launch paths go through the keeper.
Rejected:  bga itself as subreaper (orphans join bga's own Popen children: telling them apart takes a pid list bga
           does not have, and a waitpid(-1) takes another Popen's status, which CPython then reads as returncode 0);
           a cgroup (mkdir under /sys/fs/cgroup/unified: EACCES as uid 65534, measured; a user needs systemd
           delegation, and v1 hosts have no cgroup.kill); bst as pid 1 of a new pid namespace (needs a user
           namespace, and the ledger keys bst on its host pid); PR_SET_PDEATHSIG set through the patch (it fires
           when the forking job thread exits, and never reaches casd, double-forks or Popen's pre-exec child);
           tracing ancestry from /proc at the audit (lost on reparenting: every orphan read ppid 1, control probe);
           waiting with no kill (bounded only by the slowest sandbox's build); a pidfd on the keeper (readable when
           it is SIGKILLed too); reusing lane C's _source/_exited (no Broker runs under the patch, --plan refused,
           lifecycle.py:115; the latch copies _exited's contract: set once, one reader at a time); a latch keyed
           by (pid, start), the breaker's input (the keeper cannot read bst's pid when its child is the inhibitor;
           the conjunction needs no key and cannot advance a refund); clean read from the exit code (SIGTERM's
           os._exit(-1) and a failed build both exit 255).
Files:     tools/jobserver/keeper.py, tools/jobserver/controller.py, tools/jobserver/audit.py,
           tools/jobserver/lifecycle.py, tools/jobserver/bst_patch.py, tools/jobserver/bst_scheduler.py,
           tools/bst_run_wrapped.py, tools/bst_native_build_tracer.py, tools/dev_track_model.py,
           tests/jobserver_harness.py, tests/unit/test_a_dead_bsts_refund_waits_for_its_sandboxes.py,
           tests/unit/test_the_patched_scheduler_holds_one_token_per_job.py, docs/design/jobserver-protocol.md,
           docs/guides/jobserver.md, .github/workflows/ci.yml
Size:      ~640 (keeper ~140, controller ~30, audit ~10, lifecycle ~8, bst_patch ~12, bst_scheduler ~8,
           run_wrapped ~15, tracer ~25, track model 1, harness ~150, walk test ~12, guard ~200, protocol ~12,
           guide ~8, ci ~20)
Guard:     tests/unit/test_a_dead_bsts_refund_waits_for_its_sandboxes.py, in the container: a stand-in bst (the real
           bst_scheduler books: an implicit slot and 3 vault tokens with acquire rows under its pid) runs 8 elements
           4 at a time, each a sandbox in its own session (the make wrapper over GNU make, recipes logging start and
           end, each make >= 2 recipes of >= 3 s left at the kill), through run_wrapped with the keeper,
           Pool(dynamic) at ceiling 4; kill -9 of the stand-in's pid at 2 s: the most recipes overlapping <= 4, the
           first bst-scheduler `leaked` row's t >= the last recipe's end, the final row balanced true, no process
           of the tree alive after. Keeper cases on stand-ins: kill -9 of bst and of bst's group, SIGTERM and
           SIGUSR1 to the keeper (D, nothing left, rc mirrored); SIGKILL of the keeper (EOF: no refund, final
           balanced null); a clean exit with C and a daemon left (D at once, the daemon alive; the test ends it by
           its recorded pid); os._exit(255) with an orphan (D only after it); a stopped orphan (D before the KILL
           step); casd's stand-in ending after the sandbox's; pgrep -f bst not matching the keeper; a double-fork
           with setsid; a pid namespace and the own-/proc refusal (unshare, skipped unless root); a TERM-proof child
           with the KILL step past the give-up (no D). Walk: bst's death leaves its jobs running as orphan sandboxes
           taking client tokens until the drain; faults: the keeper killed (EOF), bst restarted between bst1's reap
           and D1 (bst2 drained first: bst1's key waits), the byte landing between _gone_holders' two refreshes, an
           orphan outliving the give-up, bst's pid handed out again after D, ENOSPC on the leaked append. CI:
           13-mixed-graph patched, bst kill -9'd mid-build: final balanced true, no buildbox-run left.
Mutation:  keeper.py skips the prctl: the control writes D at once with every orphan at ppid 1, and the refund's t
           reads before the last recipe's end; also: the audit ignoring the gate (overlap and t red), D before
           ECHILD (red), hold_scheduler replacing the latch list (the restart arm red), bst_patch writing C without
           idle() (a stand-in cli exiting by code holding a token with a sandbox up), forwarding after the reap
           (the reused-pid arm),
           _judged_at_read booking a withheld key gone (the SIGKILL-the-keeper case reads balanced, not null)
Class:     product (R5)
Invariant: every byte the scheduler reads from the vault goes home once - by settle, or by the leak audit once
           bst's pid is gone and every keeper so far has written D - and 1 + scheduler tokens + client tokens
           <= ceiling at every step, however bst dies, per live bst. UX-2210's two exceptions (bga's killpg SIGKILL; SIGTERM
           inside Popen) are dropped. What survives is accounting, not the bound: one token lost to a death between
           read and row or row and write (UX-2213), and a keeper that dies or gives up without D leaves bst's
           tokens unrefunded and the final row balanced null - lose, never mint. Walk: tests/jobserver_harness.py,
           scheduler arm, with the faults above.
Proof:     1. "is every live process of bst's tree under the keeper?": PR_SET_CHILD_SUBREAPER set before the fork;
           the kernel reparents an orphan to its nearest living subreaper ancestor in its pid namespace, else that
           namespace's init, itself a descendant; the init's death kills its namespace. Only the kernel changes a
           parent. Measured: kill -9 of bst sent its 4 children to the keeper; a double-fork with setsid, at once;
           kill -9 of unshare (bwrap's outer process) sent the namespace's init to the keeper.
           2. "has bst's tree left?": waitpid(-1, __WALL) in the keeper answering ECHILD with the child reaped: its
           child list, live or zombie, changed only by the kernel and the keeper's own waits, in its one thread;
           with 1 no descendant lives and none can fork again. The children it signals are read from a /proc
           that readlink(/proc/self) proves is its own namespace's (checked before the fork).
           3. "who says so?": D, written only after 2, or at a clean reap (3a), by the keeper alone: bga closes its
           write end after Popen, the keeper marks its own non-inheritable, and Popen's close_fds closes it in bst.
           3a. "may a clean exit skip the drain?": C, written by bst's own interpreter after cli() returned with
           idle() true; TokenResources moves tokens only on bst's loop, inside Scheduler.run, which has returned:
           bst has no open hold, so this D gates nothing. C on any other end (a signal, os._exit) is impossible:
           both skip main()'s write. No C (the inhibitor closed the fd, a token kept) takes the abnormal path.
           4. "may the audit refund this key?": every latch drained, each moved once from pending, by _drained()
           on the audit thread or by stop() after that thread's join; a latch is added before its spawn, so a
           bst's rows can only start after its latch exists; adding one closes the gate, never opens it; and
           (pid, start) gone or restarted as today (UX-1534).
           5. "is this process mine to signal?": the keeper signals its unreaped children (a zombie keeps its pid and
           group until the keeper reaps it, in the same loop) and never its own group (bst has its own session,
           and setpgid cannot cross sessions); bga signals only the keeper, its unreaped child.
           6. "what bounds the wait?": the keeper's clock from an abnormal reap: TERM and CONT at 0, casd once alone,
           KILL at 15 s, exit at 45 s; without D, 4 gives no refund, and the final row reads balanced null.
Split:     one track: the Proof joins the keeper, the C byte and the latch, and the guard needs all three
Question:  none
Model:     opus medium (dev_track_model.py: writes tools/jobserver/lifecycle.py and bst_scheduler.py; keeper.py
           joins CONCURRENT here)
```

**Bst's death, state by state** (the keeper's child is bst, or the inhibitor around it):

| Death | What happens | bst's refund |
|---|---|---|
| SIGKILL of bst alone, a C-extension crash, an OOM kill of bst | the keeper reaps it; sandboxes, casd and any Popen child reparent to the keeper: TERM and CONT, casd last, KILL at 15 s | after D |
| SIGKILL of bst's group | bst's group is its own session; the keeper is outside it and lives | after D |
| bga's escalation | SIGINT, SIGTERM to the keeper's group, forwarded to bst's while it is unreaped; the SIGKILL step is SIGUSR1: the keeper SIGKILLs bst's group, then the abnormal path | after D |
| bst exits by code (a pass or a failed build), C written | D at once; nothing is ended, a daemon a fetch left lives on as today; settle sent bst's tokens home | nothing held |
| bst exits by code without C (a token kept to the audit, or the inhibitor closed the fd) | the abnormal path | after D |
| SIGTERM (`os._exit(-1)`), or SIGTERM inside a sandbox's `Popen` | no C; the forked child, before or after exec, reparents to the keeper; the abnormal path | after D |
| the keeper killed (SIGKILL, OOM) | EOF without D; the tree reparents to init | never: final balanced null |
| bga dies | the keeper, in its own session, lives on; with no PoolController nothing is refunded or lent; bst runs on as today (`UX-157`) | none: no audit |
| a second bst under the same pool (the walk's restart) | its latch is added; bst1's key still needs D1 | after every D |
| pid reuse after the orphans are reaped | the gate reads pipes, never a pid; the key's (pid, start) is the audit's test as today | after D |
| a double-fork, a setsid, a nested pid namespace, a stopped orphan | parentage is kept through setsid; an orphan reparents to the keeper, a namespace's members die with their init; CONT wakes a stopped one for its TERM | after D |
| a sandbox that never exits | KILL at 15 s; one that SIGKILL cannot end (D state) outlives the keeper's 45 s | never: final balanced null |
| bga's /proc is not its pid namespace's | `--bst-patch` refused before the pool opens; the keeper's own check exits 2 | no capture |

**Probe readings** (`/tmp/claude-0/r224-arch/`; the kernel is 6.18, the container root, Python 3.13):

```text
$ G=3 python3 drive.py          # v1's subreaper keeper; fakebst: sandbox in own session, casd-like setpgrp,
                                # double-fork+setsid, unshare --pid --fork (bwrap-like)
keeper: orphans [3801, 3802, 3803, 3804, 3806]      # 3806 (the setsid'd grandchild) had ppid 3799 before the kill
after kill -9 bst: 3804 (unshare) ppid 3799, its namespace init 3807 alive under it, the rest gone after TERM
keeper: drained after 3.07s     # the namespace init ignored TERM: ended by the KILL step at G
keeper exited 0; pipe: b'D'; descendants still alive: []
$ G=3 python3 drive2.py         # kill -9 of the host-side unshare while bst lives
NOSUB= keeper 3884 bst 3885: unshare killed, ns init 3892 ppid -> 3884
$ NOSUB=1 G=3 python3 -u drive2.py   # control: no prctl
NOSUB=1 keeper 4265 bst 4266: unshare killed, ns init 4273 ppid -> 1
keeper: drained after 0.00s
  after kill -9 bst, ppids: {4267: 1, 4268: 1, 4269: 1, 4270: 1, 4273: 1, 4274: 4273, 4271: 4268}
$ G=2 GU=6 python3 drive3.py ...     # keeper2.py: v1's synchronous loop
kill -9 bst                        keeper rc   -9 after  2.07s  pipe b'D'    live descendants 0
kill -9 bst's group                keeper rc   -9 after  2.03s  pipe b'D'    live descendants 0
SIGTERM keeper (bga's 2nd step)    keeper rc  -15 after  2.03s  pipe b'D'    live descendants 0
SIGUSR1 keeper (bga's kill step)   keeper rc   -9 after  2.03s  pipe b'D'    live descendants 0
SIGKILL keeper                     keeper rc   -9 after  0.01s  pipe b''     live descendants 8
$ G=2 GU=6 python3 -u drive4.py clean exit255 kill9 stopped casd    # keeper3.py: v2
clean    rc    0  0.62s pipe b'D'  alive-after 1  pgrep -f matches keeper: False  | keeper: clean exit, D at once, nothing ended
exit255  rc  255  0.62s pipe b'D'  alive-after 0  pgrep -f matches keeper: False  |
kill9    rc   -9  0.02s pipe b'D'  alive-after 0  pgrep -f matches keeper: False  |
stopped  rc   -9  0.02s pipe b'D'  alive-after 0  pgrep -f matches keeper: False  |   # SIGSTOPped orphan, CONT after TERM
casd     rc   -9  0.02s pipe b'D'  alive-after 0  pgrep -f matches keeper: False  |
$ G=3 GU=6 python3 -u drive4.py order; cat order.log     # sandbox takes 0.5 s to exit on TERM, casd 0
sandbox 1797589418.678
casd 1797589418.685            # casd TERMed only once the sandbox was gone
$ ... drive4f.py order (the same keeper, all children in one round: control)
casd 1797589419.312
sandbox 1797589419.812         # casd gone 0.5 s before the sandbox finished
$ BGA_KEEPER_ARGV='["true"]' unshare --pid --fork python3 -I keeper3.py 1     # the parent's /proc
keeper: refused: /proc is not this pid namespace's
rc 2
$ setpriv --reuid 65534 --regid 65534 --clear-groups mkdir /sys/fs/cgroup/unified/r224probe
mkdir: cannot create directory '/sys/fs/cgroup/unified/r224probe': Permission denied
$ ls /proc/self/task/$$/children   -> absent (CONFIG_PROC_CHILDREN off)
```

Not measured here: real `buildbox-run` under the keeper (no buildbox in this container), and whether
`systemd-inhibit` passes the C fd to bst (if it closes it, a clean exit takes the abnormal path: v1's behaviour,
safe); the CI step is the buildbox reading. Read, not run: 2.8.2 starts each sandbox from bst's process with
`start_new_session=True` (`_sandboxbuildboxrun.py:223-229`) and casd with `process_group=0`
(`casdprocessmanager.py:150-160`), both bst's children by fork, so both are the keeper's descendants.

**Pass 2, answered in the build** (round 224 lane P, one line each):

| Attack | Answer |
|---|---|
| M1 plain path | code: `bst_run_wrapped.start_build` makes both paths' proc and sets `kill_signal = SIGUSR1` with a keeper; the tracer's plain `Popen` path calls it; guard: `test_the_plain_paths_kill_step_reaches_bst_through_the_keeper` |
| M2 gate order | code and Route: `audit_leaks` reads `_drained()` after `_gone_holders` returns; guard: the controller case forces a hold, an acquire and a death inside the tail read, and the walk reddens the gate-first order (seed 17) |
| M3 C mutation | kept `idle()`; the mutation is now a stand-in cli exiting by code holding a token with a sandbox up (`test_a_clean_exit_holding_a_token_takes_the_drain`), which reddens |
| L4 restart window | Decision: the bound is per live bst; bst2's implicit slot beside bst1's draining orphans is one over, a window only a second bst under one pool opens (no production caller); the walk counts each bst's builds past its first |
| L5 launcher closing fds | Decision: `C` meets `EBADF` (swallowed) and a clean exit takes the drain - safe, v1's behaviour under `--inhibit` |
| L6 E2BIG | code: bst's argv rides in `BGA_KEEPER_ARGV_<n>` chunks of 64 KiB, each under MAX_ARG_STRLEN; guard: 4200 targets (> 128 KiB of JSON) reach bst whole |
| L7 EPIPE | code: the keeper's line is one unbuffered `os.write(2)` (a buffered print exited 120 at shutdown, measured); `C` and `D` writes swallow `OSError`; guards: both bga-gone cases and `test_a_c_write_to_a_gone_keeper_keeps_bsts_exit` |
| Pass 1's pin | guard: each recipe's TERM trap logs its end, after 1.5 s of unstaging (past one audit interval) |

`bst_scheduler.idle()` reads a `weakref.WeakSet` of every `TokenResources`: one freed holds no token a loop moves.

## Attacks

### Pass 1, on Decision v1 (breaker design pass, `3cd32b892`)

Probes over `/tmp/claude-0/r224-brk-2220/` on the architect's `keeper2.py` (the Route's loop); none in the repo.

1. latch · the latch is one bit for every `bst-scheduler` key, and `hold_scheduler(fd)` resetting it can *advance*
   a refund, not only delay it: bst1 dies, keeper1 still draining (pending) or SIGKILLed (`never`, its tree now
   init's); a second `hold_scheduler(fd2)` drops fd1; bst2 dies with no sandboxes, keeper2 writes D at once, and
   the audit refunds bst1's key while bst1's sandboxes still build - over the ceiling. The harness's restart arm
   reaches it (`_bst_step` -> `_start_bst` after the reap, `tests/jobserver_harness.py:2117-2118`); no production
   caller launches twice today. **High.** Key the latch by the scheduler key (pid, start) -> its own fd; `never`
   is terminal; a later `hold_scheduler` touches no other key's latch. Walk arm: restart between bst1's reap and D1.
2. guard · "no process of the tree alive after" cannot redden on the prctl mutation: `run_wrapped` reads stdout
   to EOF, and the orphans hold it. Keeper with `NOSUB=1`, two own-session sandboxes on inherited stdout, bst
   `kill -9` at 1 s: D read at 1.08 s, `run_wrapped` returned at 4.08 s, nothing left alive. Only the overlap
   reddens, and only if recipes outlast the 1.0 s audit (`JOBSERVER_AUDIT_INTERVAL_S`) after the kill; the base
   reads `balanced true` too (bst's tokens refunded). **Medium.** Pin each make to >= 2 recipes of >= 3 s left at
   the kill, and assert D's read time >= the last recipe's end from the recipe log.
3. route · children found by `/proc/*/stat` ppid without the own-`/proc` test `audit.py` already carries
   (`_is_zombie`/`_vouched`: `readlink("/proc/self") != getpid()`). Keeper at inner pid 3 under `unshare --pid
   --fork` with the parent's `/proc`: 50+ rounds with 0 targets, the TERM-proof orphan never signalled, no D at
   the give-up: every scheduler token lost. **Medium.** Refuse (no keeper, so no `--bst-patch`) when `/proc/self`
   is not this pid.
4. keeper · `hit()` swallows only `ProcessLookupError` (`keeper2.py:27`), and `os.write(fd, b"D")` meets EPIPE once
   bga is gone (SIGPIPE ignored): a child it may not signal (a setuid helper that set its real uid) or a closed
   read end ends the loop on a traceback - no D, rc 1 not bst's, the rest to init. By line; a setuid stand-in
   cannot be reached as uid 65534 under `/tmp/claude-0` (0700). **Low.** EPERM per target skipped; any error in
   the loop keeps draining; the guard's "unkillable stand-in" must not be built from EPERM.
5. keeper · `pkill -f bst` matches the keeper (its argv carries bst's): `pgrep -f -s <keeper> bst` returned the
   keeper's pid; with `-9` the pipe reads `b''`: every scheduler token lost, final null. **Low.** Name it in the
   guide, or keep bst's argv out of the keeper's (a pipe or env).
6. keeper · a stopped orphan (bst's SIGTSTP path, then bst killed) ignores the TERM round: D at 1.02 s with G=1,
   i.e. always the full 15 s. **Low.** SIGCONT after each TERM.

Suspects (not reproduced): casd's group TERMed in the same round as each `buildbox-run` (all children at once), so
a sandbox that unstages through casd may leave staging or fuse mounts; a daemon a host-side fetch leaves (ssh
`ControlPersist` master, `gpg-agent`) now TERMed at bst's normal exit; under item 3, a host pid number from the
parent's `/proc` signalled in the keeper's namespace; a namespaced client holder judged gone by its invocation
(`audit.py:648-650`) while its namespace still runs between TERM and KILL - closed by `--die-with-parent` in the
real argv (`tests/unit/test_capture_diagnostics.py:29-30`), open for a sandbox without it.

Tried with no break: `killpg` forwarding to a group of only bst's zombie (succeeds; ESRCH only after the reap);
a TERM-proof daemonizing chain (setsid each generation, 2 ms life) - caught at the KILL step, D at 1.03 s; pid
reuse between the scan and the kill (only the keeper reaps its children, in the same thread); D between
`_gone_holders`' refreshes (D follows bst's reap, so its rows are final; the identity check holds); a bga fork
holding the write end (EOF becomes EAGAIN: both refund nothing); bst's `ControlPersist`-style orphan during the
build (reparents to the keeper, reaped). Not tried: real buildbox, a frozen or D-state process, OOM of the keeper.

### Pass 2, on Decision v2 (breaker design pass, `3ff96c89c`)

Probes in `/tmp/claude-0/r224-brk-2220b/` (`probe.py`, `e2big.py`, on a copy of the architect's `keeper3.py`); BuildStream
read from the 2.8.2 wheel in `/tmp/claude-0/r224-arch/src`. new Highs: 0.

1. route · **Medium** · the plain `Popen` path (no `--wrapped-log`, no `--run-dir`: `bst_native_build_tracer.py:3679-3685`)
   calls `shutdown_build_group(proc)` on a plain Popen, so the last step is `getattr(proc, "kill_signal", SIGKILL)`'s
   default; the keeper's group holds only the keeper. Copy of keeper3, a stand-in bst with an own-session sandbox,
   `killpg(getpgid(keeper), SIGKILL)` at 1 s: keeper rc -9, latch `b''`, bst alive, sandbox alive. On the base the same
   step kills bst's own group (`UX-157`). Set `kill_signal` where the proc is made, both paths, and add a plain-path case.
2. latch · **Medium** · Proof 4 ("a latch is added before its spawn, so a bst's rows can only start after its latch
   exists") holds only if `audit_leaks` reads the gate after `_gone_holders`' second refresh. Read first, a hold, spawn,
   acquire and kill -9 between the gate read and the tail read refunds bst2's key on D1 alone, its orphans running. The
   walk forces that interleaving; production needs it inside one audit. The Route should name the order (gate after tail).
3. guard · **Medium** · the mutation "bst_patch writing C without idle() (the os._exit-holding case red)" cannot redden
   there: `os._exit` skips main()'s handler, so no C is written with or without the check (the Decision's own 3a). Only a
   SystemExit with held > 0 and a sandbox still alive reddens it. Real bst cannot reach that state: `Scheduler.run`'s
   `ThreadPoolExecutor` joins every job thread, and each waits on its buildbox-run (`scheduler.py:168`, `_run_buildbox`).
   That join, not idle(), is why C is true. idle() reads tokens, and the implicit-slot build holds none. Use a stand-in
   cli that exits with a token held and a sandbox up, or drop the mutation.
4. bound · **Low** · the restart arm: bst2's first build takes bst's implicit slot with no vault read
   (`bst_scheduler.py` `reserve`, `running == 0`) while bst1's orphans, one on bst1's implicit slot, run until keeper1's
   TERM lands (up to the 15 s KILL). That is two "1"s, over the ceiling by one. The harness checks `V + P + H <= pool`
   (`jobserver_harness.py:1385-1388`) and never counts builds, so the arm reads green. Say the bound holds per live bst,
   or start bst2 only after D1.
5. C · **Low** · a launcher that closes fds past 2 takes every clean exit down the abnormal path: a stand-in inhibitor
   (`closerange(3, 4096)`, exec) around a bst that writes C after an exit-0 run gives `EBADF` on C; the keeper TERMed the
   daemon bst left, latch D. Whether systemd-inhibit 255 forks with all fds closed is a suspect (no system bus here). The
   v1 behaviour then comes back under `--inhibit`: a fetch's ssh master or gpg-agent is ended at a passing build.
6. route · **Low** · `BGA_KEEPER_ARGV` is one env string, capped at `MAX_ARG_STRLEN` (128 KiB): a bst argv of 4200
   targets (134426 bytes of JSON) runs as argv (rc 0) and fails as env, `[Errno 7] Argument list too long`. 3200
   targets (102426 bytes) pass. The capture never starts, with no tokens moved.
7. keeper · **Low** · by line: two writes are not swallowed. "A round's error is one stderr line": printing to a pipe
   whose reader is gone (bga dead) raises BrokenPipeError inside the handler, ending the drain, with the tree left to
   init. bst's C write, when the keeper is gone (EPIPE) or the fd is closed, raises in place of the re-raise and turns
   the exit code into the `App._global_exception_handler` BUG path. Suppress both.

Pass 1 re-read against v2's text: 1 closed (conjunction, `never` terminal, a later hold only delays), 2 closed (the
t >= last recipe end pin reddens the no-prctl mutation). The keeper TERMs recipes at once and a TERMed recipe logs no
end, so "end" must come from a trap or the death time, or overlap reads open intervals. 3, 4, 5 and 6 are closed.
4 keeps item 7's residue.

Tried, no break: a token moved after cli() (TokenResources moves only on the loop; the loop is closed and the executor
joined before cli() raises; atexit runs after `threading._shutdown`); SIGINT during the executor join (click's Abort
gives SystemExit(1), C can be written with the implicit build still up, but the non-daemon worker is joined before exit,
so the build has ended when the keeper reads C); a C then a teardown crash (by signal: not WIFEXITED, so the abnormal
path); SIGTERM in or after the run (terminator_handler `os._exit(-1)`, so no C); C on a reused fd number (dev:ino
check). The latch after a dead keeper: every later bst-scheduler refund in the capture is withheld and the final row is
`balanced null`, with no wait anywhere in `stop()`/`_write_final` (no hang); client keys are unaffected. casd-last
against a sandbox that never exits: casd is SIGKILLed with all at 15 s; only a D-state casd outlives 45 s, and the keeper
exits then. Env: `BGA_KEEPER_ARGV` popped in the keeper, `BGA_KEEPER_CLEAN` popped before cli(), so neither reaches
casd, the forkserver or a sandbox, and BuildStream keys no host env. An orphan's pgid is reused only after its reap, by
the keeper. Not tried: real buildbox, real systemd-inhibit, an OOM of the keeper, a pipe core_pattern under
`RLIMIT_CORE 0`.

## Outcome (UX-2220 track, round 224 lane P, 2026-12-18)

### The gap, measured

```text
$ python3 base_reading.py <dir> <worktree>   (d3c21077e's tools: run_wrapped, Pool(dynamic) at ceiling 4, no keeper;
  the guard's stand-in bst booking real bst_scheduler rows, 8 sandboxes of the make wrapper over GNU make 4.3, 4 at a
  time, 3 recipes of 5 s each; kill -9 of the stand-in at 2 s)
recipes 12  most overlapping 7  first bst refund - last recipe end -12.12 s  final balanced True
```

The audit refunded bst's 3 tokens 1 s after its death; the orphan makes' relays took them: 7 recipes at ceiling 4,
and the final row still read balanced.

### The close, measured

```text
$ python3 reading.py <dir>   (the same case through the guard: keeper.py, the latch, cmd.keeper on run_wrapped)
recipes 4  most overlapping 4  first bst refund - last recipe end +0.01 s  final balanced True  green
$ python3 -m pytest -n 2 -q tests/unit/test_a_dead_bsts_refund_waits_for_its_sandboxes.py   (verifier fixup)
30 passed in 22.52s
$ python3 sweep.py 0 300   (walk(..., scheduler=True) per seed)
0 red of 300 in 16.9s; bst died 365, restarted before the last keeper's D 187, keeper killed 76, gave up 29,
D between the tail's refreshes 17, bst-scheduler leaked rows 57      (d3c21077e: 0 red of 300)
```

Every TERMed recipe logs its end from its trap after 1.5 s of unstaging; nothing of the 4 sandboxes' sessions is
alive after. Not measured here: real `buildbox-run` and `systemd-inhibit` (neither installed); the new CI step
`Kill -9 the patched bst mid-build (UX-2220)` is that reading, its first live one CI's: `check_shape_property.py
killed-bst` reads cc1s at once <= the final row's ceiling and bst's first refund after the last cc1's END off the raw
log (synthetic: the base's 7 at 4 and a refund 2 s early red, a drained run green). The keeper cases are stand-ins,
the pid-namespace pair runs as root only. The container case's "nothing left alive" holds structurally: `run_wrapped`
reads bst's stdout to EOF, which every orphan make holds, so with the prctl skipped its recipes end before it returns;
the session reader itself is guarded instead. The walk's UX-1820 forgiveness for bst now needs a ledger cut while its
dead bst's refund waited: seed 99's cut lands after D and before the audit, so a D-only window reddens it.

### Mutation table

| Mutation | Reddened | Run |
|---|---|---|
| keeper skips the prctl | the container case (refund 12 s before the last end), 4 deaths, exit 255, casd, setsid, pid ns, give-up, plain path, C held, D-gone | 13 failed, 11 passed |
| the audit ignores the gate | the container case (t), restart latch, M2 interleaving, killed keeper; walk: 9 seeds' refund-before-D | 4 failed, 20 passed; walk 9 failed, 33 passed |
| D at the reap, before ECHILD: `_loop`'s `if alone:` read `if reaped is not None or alone:` | 12 keeper cases, the container case | 13 failed, 13 passed (at 26) |
| hold_scheduler replaces the latches | restart latch case; walk seed 3 | 1 failed, 23 passed; walk 3 failed, 39 passed |
| C without idle() | a clean exit holding a token takes the drain | 1 failed, 23 passed |
| forwarding after the reap | a signal after bst's reap is never forwarded | 1 failed, 23 passed |
| `_judged_at_read` books a withheld key gone | killed keeper: balanced false, not null | 1 failed, 23 passed |
| the gate read before `_gone_holders` | M2 interleaving; walk seed 17 | 1 failed, 23 passed; walk 2 failed, 40 passed |
| casd TERMed with the rest | casd case | 1 failed, 23 passed |
| no SIGCONT after TERM | stopped orphan (D at the 15 s KILL step) | 1 failed, 23 passed |
| bst's argv in one env string | 4200 targets (E2BIG) | 1 failed, 23 passed |
| the keeper's line unsuppressed | stderr's reader gone | 1 failed, 23 passed |
| the D write unsuppressed | D's reader gone | 1 failed, 23 passed |
| no SIGUSR1 kill step | the plain path's kill step | 1 failed, 23 passed |
| no own-/proc check | the keeper whose /proc is not its namespace's | 1 failed, 23 passed |
| the C write unsuppressed | a C write to a gone keeper | 1 failed, 23 passed |
| fixup: `pool.hold_scheduler(keeper_r)` deleted in the tracer | both launch paths: no latch on the controller | 2 failed, 49 passed |
| fixup: the tracer latches another pipe (`os.pipe()[0]`) | both paths: the latch is not the keeper's D pipe | 2 failed, 49 passed |
| fixup: the `_own_proc` refusal deleted | another namespace's /proc refuses | 1 failed, 7 passed (-k) |
| fixup: a `Z` leader with threads skipped (`_threads_left` False) | the pthread_exit orphan: no D at the give-up | 1 failed |
| fixup: `_in_sessions` reads `fields[4]` (tty_nr) | the session reader: `set()`; the cleanup leaves the orphan | 1 failed |
| fixup: `_in_sessions` skips every `Z` | the session reader misses the Z leader | 1 failed |
| fixup: `killed-bst` without `top <= ceiling` | orphans past the ceiling | 1 failed, 2 passed |
| fixup: `killed-bst` without the refund gap | the refund before the last cc1 | 1 failed, 2 passed |
| fixup: the kill step without its `killed-bst` line | the step runs that check | 1 failed |
| fixup: the walk's bst forgiveness off | walk seed 99, names 0 of a 4 shortfall | 1 red of 300 |
| head breaker (Medium, UX-157 regressed: a SIGKILLed keeper left bst building, ppid 1): bst's PR_SET_PDEATHSIG=SIGKILL deleted | a SIGKILLed keeper takes bst with it (2 s bound) | 1 failed, 31 passed |
| head breaker: the getppid() re-check after the prctl deleted | a keeper dead before the prctl: the child runs on | 1 failed, 31 passed |

Head breaker's suspect, not reproducible: `Pool._close_fds` hands the latch fds to `PoolShutdown.close`, which gives
every fd to any pool thread alive past its join (`_audit_thread` included) and the last closes it in `_thread_exits`.
Found while building: a buffered `print` to a reader-less stderr exited 120 at shutdown, so the keeper writes its line
with one `os.write(2)`. The walk's books gained bst's own rows under UX-1820's unwitnessed erasure (seed 99 of 300 read
`names 0 of a 4 shortfall` once the refund waited for `D`). `test_only_the_tracer_reaches_the_jobserver`'s submodule
case is red on d3c21077e too (the tracer's `from .jobserver.bst_patch import describe`), untouched here.

