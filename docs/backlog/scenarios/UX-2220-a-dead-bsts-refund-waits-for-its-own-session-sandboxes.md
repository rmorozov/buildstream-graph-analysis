# UX-2220: a dead bst's refund waits for its own-session sandboxes

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2213 | **Found by:** breaker on the MVP merged head a75507c63, 2026-12-15 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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

v1 (round 224, lane P), for the breaker's design pass (`UX-1904`). Read from `UX-2210` v2.1, the tracer's launch
(`run_wrapped`, the plain `Popen` path), `controller.py`'s audit and final row, `audit.py`'s liveness, and pip
BuildStream 2.8.2 (`_sandboxbuildboxrun.py:188-260`, `casdprocessmanager.py:150-160`). Probes in
`/tmp/claude-0/r224-arch/` (`keeper2.py`, `drive*.py`, stand-ins: no buildbox in the container), readings below.

```text
Route:     a keeper process, tools/jobserver/keeper.py on bga's interpreter (-I, stdlib only), is the patched launch's
           outermost argv: it sets PR_SET_CHILD_SUBREAPER, starts its argv (bst_patch.py's, or the inhibitor's
           around it) in a session of its own, and writes one byte "D" to a pipe only bga reads once waitpid(-1,
           __WALL) answers ECHILD after that child is reaped. The PoolController refunds a `bst-scheduler` key only
           once that byte is read, so a dead bst's tokens wait until no process of its tree lives. Once its child is
           reaped the keeper ends what is left: SIGTERM to each child's group at once, SIGKILL at +15 s, and at +45 s
           it exits without the byte. keeper.py: signals INT TERM HUP USR1 CHLD blocked, its child started with an
           empty mask (preexec_fn: single-threaded) and start_new_session; one loop of signal.sigtimedwait(0.05 s):
           INT/TERM/HUP forwarded to the child's group, USR1 SIGKILLs it, both only while the child is unreaped;
           CHLD reaps with waitpid(-1, WNOHANG|__WALL); children are found by /proc/*/stat ppid
           (/proc/*/task/*/children is absent here); never its own group; exits as its child did (code, or the
           same signal re-raised, RLIMIT_CORE 0). controller.py: hold_scheduler(fd) sets the latch pending (a later
           call resets it: a refund delayed, never advanced); _drained() reads fd non-blocking: b"D" -> drained,
           b"" -> never, EAGAIN or OSError -> pending; audit_leaks skips a bst-scheduler group unless drained;
           _write_final's _judged_at_read(holders, withheld) books such a key alive and unvouched, so the row is
           balanced null, `unknown` _UNVOUCHED. lifecycle.py: Pool.hold_scheduler passes it on, _close_fds closes
           it. bst_run_wrapped.py: run_wrapped wraps the launch in keeper.argv(launch, fd) after the inhibitor,
           pass_fds=(fd,), closes fd after Popen; shutdown_build_group's last step sends getattr(proc,
           "kill_signal", SIGKILL), SIGUSR1 for a keeper, so bga never SIGKILLs it. Tracer: under --bst-patch the
           pipe is made before the build, its read end given to pool.hold_scheduler, both launch paths through the
           keeper. Unpatched runs are unchanged: there are no scheduler tokens to hold. A daemon a build leaves
           running after bst exits is now ended at bst's exit; today it outlives the capture holding no token.
Rejected:  bga itself as subreaper (orphans join bga's own Popen children: telling them apart takes a pid list bga
           does not have, and a waitpid(-1) takes another Popen's status, which CPython then reads as returncode 0);
           a cgroup (mkdir under /sys/fs/cgroup/unified: EACCES as uid 65534, measured; a user needs systemd
           delegation, and v1 hosts have no cgroup.kill); bst as pid 1 of a new pid namespace (needs a user
           namespace, and the ledger keys bst on its host pid); PR_SET_PDEATHSIG set through the patch (it fires
           when the forking job thread exits, and never reaches casd, double-forks or Popen's pre-exec child);
           tracing ancestry from /proc at the audit (lost on reparenting: every orphan read ppid 1, control probe);
           waiting with no kill (bounded only by the slowest sandbox's build); a pidfd on the keeper (readable when
           it is SIGKILLed too: the byte says drained, an exit does not); reusing lane C's _source/_exited from
           broker.py (no Broker runs under the patch, --plan refused, lifecycle.py:115; the latch copies _exited's
           contract instead: set once, read by one thread at a time).
Files:     tools/jobserver/keeper.py, tools/jobserver/controller.py, tools/jobserver/audit.py,
           tools/jobserver/lifecycle.py, tools/bst_run_wrapped.py, tools/bst_native_build_tracer.py,
           tools/dev_track_model.py, tests/jobserver_harness.py,
           tests/unit/test_a_dead_bsts_refund_waits_for_its_sandboxes.py,
           tests/unit/test_the_patched_scheduler_holds_one_token_per_job.py, docs/design/jobserver-protocol.md,
           docs/guides/jobserver.md, .github/workflows/ci.yml
Size:      ~580 (keeper ~110, controller ~25, audit ~10, lifecycle ~8, run_wrapped ~15, tracer ~20, track model 1,
           harness ~140, walk test ~10, guard ~200, protocol ~12, guide ~6, ci ~20)
Guard:     tests/unit/test_a_dead_bsts_refund_waits_for_its_sandboxes.py, in the container: a stand-in bst (the real
           bst_scheduler books: an implicit slot and 3 vault tokens with acquire rows under its pid) runs 8 elements
           4 at a time, each a sandbox in its own session (the make wrapper over GNU make, 8 recipes logging start
           and end), through run_wrapped with the keeper, Pool(dynamic) at ceiling 4; kill -9 of the stand-in's pid
           at 2 s: the most recipes overlapping <= 4, the controller's final row balanced true, no process of the
           tree alive after. Keeper cases on the probe's stand-ins: kill -9 of bst, of bst's group, SIGTERM and
           SIGUSR1 to the keeper (D, nothing left, rc mirrored), SIGKILL of the keeper (EOF, no D: no refund, final
           balanced null), a double-fork with setsid, a pid namespace (unshare, skipped unless root), a TERM-proof
           child (D after the SIGKILL step), an unkillable stand-in (no D at the give-up). Walk: the harness's bst
           death leaves its jobs running as orphan sandboxes taking client tokens until the keeper's drain; faults:
           the keeper killed (EOF), the byte landing between _gone_holders' two refreshes, an orphan outliving the
           give-up, bst's pid handed out again after the byte, ENOSPC on the leaked append. CI: 13-mixed-graph
           patched, bst kill -9'd mid-build: final balanced true, no buildbox-run left (the real 2.8.2 reading).
Mutation:  keeper.py skips the prctl: the probe's control writes D at once with every orphan at ppid 1, and the
           guard's overlap reads above 4; also: the audit ignoring the latch (overlap red), D written before ECHILD
           (red), forwarding after the reap (the walk's reused-pid arm), _judged_at_read booking a withheld key
           gone (final reads balanced, not null, in the SIGKILL-the-keeper case)
Class:     product (R5)
Invariant: every byte the scheduler reads from the vault goes home once - by settle, or by the leak audit once
           bst's pid is gone and its keeper has written D - and 1 + scheduler tokens + client tokens <= ceiling at
           every step, however bst dies. UX-2210's two exceptions (bga's killpg SIGKILL; SIGTERM inside Popen) are
           dropped. What survives is accounting, not the bound: one token lost to a death between read and row or
           row and write (UX-2213), and a keeper that dies or gives up without D leaves bst's tokens unrefunded
           and the final row balanced null - lose, never mint. Walk: tests/jobserver_harness.py, scheduler arm,
           with the faults above.
Proof:     1. "is every live process of bst's tree under the keeper?": PR_SET_CHILD_SUBREAPER set before the fork;
           the kernel reparents an orphan to its nearest living subreaper ancestor in its pid namespace, else that
           namespace's init, itself a descendant; the init's death kills its namespace. Only the kernel changes a
           parent. Measured: kill -9 of bst sent its 4 children to the keeper; a double-fork with setsid, at once;
           kill -9 of unshare (bwrap's outer process) sent the namespace's init to the keeper.
           2. "has bst's tree left?": waitpid(-1, __WALL) in the keeper answering ECHILD with the child reaped: its
           child list, live or zombie, changed only by the kernel and the keeper's own waits, in its one thread;
           with 1 no descendant lives and none can fork again.
           3. "who says so?": the byte D, written only after 2, by the keeper alone: bga closes its write end after
           Popen, the keeper marks its own non-inheritable, and Popen's close_fds closes it in bst.
           4. "may the audit refund this key?": the latch, moved once from pending, by _drained() on the audit
           thread or by stop() after that thread's join; and (pid, start) gone or restarted as today (UX-1534).
           Both hold only after every sandbox that bst's tokens stood for, and every client token under it, is gone.
           5. "is this process mine to signal?": the keeper signals its unreaped children (a zombie keeps its pid and
           group until the keeper reaps it, in the same loop) and never its own group (bst has its own session,
           and setpgid cannot cross sessions); bga signals only the keeper, its unreaped child.
           6. "what bounds the wait?": the keeper's clock from the reap: TERM at 0, KILL at 15 s, exit at 45 s;
           without D, 4 gives no refund, and the final row reads balanced null.
Split:     one track: the Proof joins the keeper and the latch, and the guard needs both
Question:  none
Model:     opus medium (dev_track_model.py: writes tools/jobserver/lifecycle.py; keeper.py joins CONCURRENT here)
```

**Bst's death, state by state** (the keeper's child is bst, or the inhibitor around it):

| Death | What happens | bst's refund |
|---|---|---|
| SIGKILL of bst alone, a C-extension crash, an OOM kill of bst | the keeper reaps it; sandboxes, casd (its own group, `casdprocessmanager.py:150`) and any Popen child reparent to the keeper: TERM, KILL at 15 s | after D |
| SIGKILL of bst's group | bst's group is its own session; the keeper is outside it and lives | after D |
| bga's escalation | SIGINT, SIGTERM to the keeper's group, forwarded to bst's while it is unreaped; the SIGKILL step is SIGUSR1: the keeper SIGKILLs bst's group, then each orphan | after D |
| bst exits normally, a sandbox still being reaped | reaped; what is left gets TERM, then KILL; settle already sent bst's tokens home | nothing held |
| SIGTERM inside a sandbox's `Popen` | `os._exit`; the forked child, before or after exec, reparents to the keeper | after D |
| the keeper killed (SIGKILL, OOM) | EOF without D; the tree reparents to init | never: final balanced null |
| bga dies | the keeper, in its own session, lives on; with no PoolController nothing is refunded or lent; bst runs on as today (`UX-157`) | none: no audit |
| pid reuse after the orphans are reaped | the gate reads a pipe, never a pid; the key's (pid, start) is the audit's test as today | after D |
| a double-fork, a setsid, a nested pid namespace | parentage is kept through setsid; an orphan reparents to the keeper, a namespace's members die with their init | after D |
| a sandbox that never exits | KILL at 15 s; one that SIGKILL cannot end (D state) outlives the keeper's 45 s | never: final balanced null |

**Probe readings** (`/tmp/claude-0/r224-arch/`; the kernel is 6.18, the container root, Python 3.13):

```text
$ G=3 python3 drive.py          # subreaper keeper; fakebst: sandbox in own session, casd-like setpgrp,
                                # double-fork+setsid, unshare --pid --fork (bwrap-like)
keeper: orphans [3801, 3802, 3803, 3804, 3806]      # 3806 (the setsid'd grandchild) had ppid 3799 before the kill
after kill -9 bst: 3804 (unshare) ppid 3799, its namespace init 3807 alive under it, the rest gone after TERM
pidfd readable before keeper exit: False
keeper: drained after 3.07s     # the namespace init ignored TERM: ended by the KILL step at G
keeper exited 0; pidfd readable: True pipe: b'D'; descendants still alive: []
$ G=3 python3 drive2.py         # kill -9 of the host-side unshare while bst lives
NOSUB= keeper 3884 bst 3885: unshare killed, ns init 3892 ppid -> 3884
$ NOSUB=1 G=3 python3 -u drive2.py   # control: no prctl
NOSUB=1 keeper 4265 bst 4266: unshare killed, ns init 4273 ppid -> 1
keeper: orphans []
keeper: drained after 0.00s
  after kill -9 bst, ppids: {4267: 1, 4268: 1, 4269: 1, 4270: 1, 4273: 1, 4274: 4273, 4271: 4268}
$ G=2 GU=6 python3 drive3.py ...     # keeper2.py: the synchronous design above
kill -9 bst                        keeper rc   -9 after  2.07s  pipe b'D'    live descendants 0
kill -9 bst's group                keeper rc   -9 after  2.03s  pipe b'D'    live descendants 0
SIGTERM keeper (bga's 2nd step)    keeper rc  -15 after  2.03s  pipe b'D'    live descendants 0
SIGUSR1 keeper (bga's kill step)   keeper rc   -9 after  2.03s  pipe b'D'    live descendants 0
SIGKILL keeper                     keeper rc   -9 after  0.01s  pipe b''     live descendants 8
$ setpriv --reuid 65534 --regid 65534 --clear-groups mkdir /sys/fs/cgroup/unified/r224probe
mkdir: cannot create directory '/sys/fs/cgroup/unified/r224probe': Permission denied
$ ls /proc/self/task/$$/children   -> absent (CONFIG_PROC_CHILDREN off)
```

Not measured here: real `buildbox-run` under the keeper (no buildbox in this container); the CI step is that
reading. Read, not run: 2.8.2 starts each sandbox from bst's process with `start_new_session=True`
(`_sandboxbuildboxrun.py:223-229`) and casd with `process_group=0` (`casdprocessmanager.py:150-160`), both bst's
children by fork, so both are the keeper's descendants.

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
