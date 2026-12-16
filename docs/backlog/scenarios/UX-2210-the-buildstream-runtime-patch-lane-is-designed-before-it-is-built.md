# UX-2210: the BuildStream runtime-patch lane is designed before it is built

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Ruslan, 2026-12-15: one jobserver should serve both BuildStream's `builders` and each element's `max-jobs`.
BuildStream 2.8.2 has no scheduler or sandbox plugin API (plugins are element and source kinds only), so the
experiment patches the installed `bst` at runtime from a bga launcher, leaving the wheel, the project and its
cache keys untouched. Read in 2.8.2: `builders` is the counter `_scheduler/resources.py` `Resources.reserve()`,
called from `_scheduler/queues/queue.py:228` `harvest_jobs()` over a depth-ordered heap, the slot held for the
whole build job (staging, sandbox, commit); `max-jobs` is the protected `%{max-jobs}` in the plugins'
`environment-nocache` (`MAKEFLAGS: -j%{max-jobs}`, cmake and meson `JOBS`); the sandbox is
`sandbox/_sandboxbuildboxrun.py:110` `_execute_action`, `Popen([buildbox-run ...], close_fds=True)`, its
environment inside the Action's `Command`. bga today runs two pools: the admission FIFO
(`BST_TRACE_ADMISSION_POOL`) and the vault. Argument in the analysis doc (https://claude.ai/artifact/J1mkzfpqvWVmHfXTw5PBQC).

This is a systems lane (`UX-1904`): one Decision with `Proof:` and the breaker's `## Attacks` before code.

## Decomposition

surfaces: a new launcher module under `tools/` (the patch), `tools/native_trace/bwrap_shim.py` (admission),
`tools/jobserver/controller.py` (the seed), `bga/cli.py` (the switch), `docs/design/jobserver-protocol.md`
guards: one per route row UX-2211..2215, each named in the Decision
gap: no Decision says where the builder token is taken, who holds it, or how a cancelled job returns it
track: architect, then breaker on the design; the rows UX-2211..2215 take their Files, Guard, Mutation,
Invariant and Proof from it

## Required Fix

A Decision section in this file covering: the launcher's entry (`buildstream._frontend:cli` in bst's own
interpreter) and its version refusal; where the builder token is taken (scheduler reservation vs the sandbox
run, `UX-2215`); the token's owner per state (ready, staging, sandbox, commit, failed, cancelled, SIGTERM,
SIGTSTP); how the pool's seed changes once the implicit slot becomes an explicit admission token (`UX-2211`);
what stays in the `bwrap` shim and what moves into the patch; the implementer model per row (`UX-1906`).

**Invariant:** every byte read from the vault is written back once, by the process that read it or by the
audit, and the pool never lends past `ceiling`.

## Decision

v2 (MVP, Ruslan 2026-12-15: UX-2211's slice, UX-2212, UX-2213), answering breaker pass 1. Read from
BuildStream 2.8.0-2.8.2's `_scheduler/`, `_signals.py`, `_frontend/app.py`, `utils.py` and
`sandbox/_sandboxbuildboxrun.py` (byte-identical across the three in every function hashed) and bga's tracer,
pool and protocol v6.

```text
Revised:   v1 -> v2. SIGTERM is terminator_handler's os._exit, so bst's tokens come home by the audit and
           --jobserver-pool fixed (no audit) is refused (1); the Invariant names the killpg exception (2);
           a release keeps its token for the next harvest and a settle callback writes the excess home
           after it (3); the patched vault opens at the cgroup-capped full width, read at the Pool (4);
           the 3.10 check is a 3.10 venv running check mode, which loads and exercises bst_scheduler.py
           (5); 26 hashed functions (v2 said 25), every one the Proof reads (6); release and settle never raise (7);
           module bodies are imports and definitions (8); sys.path[0] dropped only when it is the
           script's directory (9); the trampoline's python read by shlex in its three quotings (10).
Amended:   v2 -> v2.1 for pass 2, no re-architecture: the Invariant's exception adds SIGTERM inside a
           sandbox's Popen (11); UX-2211's guard reads unpatched --builders 16 as 0 and 0, without
           --builders 7 and 3, UX-858's seed unmoved (12); the patched clamp floors at 0 (13); the
           never-raise line is written through a guard that swallows OSError, EPIPE included (14);
           selftest writes rows to a scratch ledger and installs on a stub BuildQueue (15); 29 hashed
           objects, the count fixed and Scheduler._handle_exception, ._interrupt_event and
           App._global_exception_handler added (16); remote execution runs patched and under-uses, said (17).
Route:     a stdlib-only pair under tools/jobserver/, run by bst's own interpreter as its script, hashes
           29 sources and only then wraps BuildQueue.__init__, so the build queue's _resources is a proxy:
           a reservation past bst's one floating implicit slot spends a token bst already holds, else
           reads one vault byte non-blocking; a release keeps its token for the same iteration's harvest
           and a settle callback writes the excess home. Tokens bst still holds when it dies (SIGTERM's
           os._exit, a crash, kill -9) come home by the PoolController's leak audit, so the patch refuses
           every pool without one (fixed, --plan); admission is refused; the vault opens at its full
           lendable width capped by the cgroup share, not cores - builders, not max-jobs - 1.
Rejected:  patching Resources.reserve/release (CacheQueryQueue reserves the same [PROCESS, CACHE] on the
           same instance: cache queries would take CPU tokens); copying harvest_jobs/_job_done (bodies to
           keep in step; the proxy needs only their call sites, which the hashes pin); every builder a
           token, seed at ceiling (pool floor 0 or one leaked token and _sched sees no active job and stops
           the loop with elements ready); our own _signals.terminator callback writing tokens home on
           SIGTERM (it runs inside terminator_handler at any bytecode of reserve or release, so it needs a
           re-entrant state machine, and an entry left on terminator_stack makes the next Scheduler.run's
           terminator not outermost, so it never installs the handler); writing home at release (a make
           blocked on the vault wins the byte before harvest: 54-58 of 60 rounds taken at 0 ms of loop
           work, 0 of 60 at 5 ms, breaker race_gap.py); PYTHONPATH/sitecustomize (reaches every python bst
           spawns); importing bga inside bst (bga needs 3.11, bst 3.10); a __version__ compare; a blocking
           read in a job thread; an atexit write-back (a refused release row plus a write mints).
Files:     tools/jobserver/bst_patch.py, tools/jobserver/bst_scheduler.py, tools/bst_native_build_tracer.py,
           tools/jobserver/_io.py, tools/bst_run_wrapped.py, bga/cli.py, tools/bga_snapshot.py,
           tools/dev_track_model.py, tests/jobserver_harness.py,
           tests/unit/test_the_bst_patch_refuses_moved_code.py,
           tests/unit/test_the_patched_scheduler_holds_one_token_per_job.py,
           tests/unit/test_the_patched_pool_seeds_its_full_width.py, docs/design/jobserver-protocol.md,
           docs/guides/cli.md, docs/guides/jobserver.md, .github/workflows/ci.yml
Size:      ~1150 over three tracks (below)
Guard:     one per row below; the shared one is test_the_patched_scheduler_holds_one_token_per_job.py
Mutation:  per row below
Class:     product (R5)
Invariant: every byte the scheduler reads from the vault goes home once - by settle, or by the leak audit
           once bst's pid is gone - and 1 + scheduler tokens + client tokens <= ceiling, except after bga's
           killpg SIGKILL of bst's group: sandboxes run in sessions of their own and may outlive bst while
           the audit refunds its tokens, until bga's teardown ends; and after a SIGTERM that lands while a
           job thread is inside _run_buildbox's Popen (fork to exec of one sandbox command): kill_proc raises
           NameError, terminator_handler passes it and os._exits, and that child lives on in its own session
           (deferred, both: hold the refund until bst's descendants are gone, bga as child subreaper)
Proof:     per row below; every answer is state only bst's loop thread or the kernel changes
Split:     UX-2212 first; then UX-2211 slice || UX-2213 (both need UX-2212's tracer flag; UX-2213 its
           loader and CONCURRENT line); breaker pass 2 on this v2 before any implementer (UX-1904)
Question:  none
```

**Token owner per state** (one builder token = the implicit slot of that sandbox's top client):

| State | Holder | How it goes home |
|---|---|---|
| ready, pending, cache query | none: no token; CacheQueryQueue, fetch, pull, push, track keep stock | - |
| first build while none runs | none: bst's implicit slot, which floats to whichever build is left | - |
| reserved, staging, sandbox, commit, retry | bst's pid (`tool` `bst-scheduler`); a retry keeps it | its release |
| OK, SKIPPED, FAIL, PERM_FAIL; SIGINT (non-interactive: `stream.terminate`), casd died | bst, between its release and settle | the next harvest spends it, else settle: row, then byte |
| SIGTERM (`terminator_handler`: each sandbox's `kill_proc`, then `os._exit(-1)`) | bst's dead pid | the leak audit once bst is a zombie or reaped, after the sandboxes `kill_proc` ended; a sandbox forked inside `Popen` when it lands is the Invariant's exception |
| SIGTSTP (`suspend_handler`), SIGINT's prompt | bst, stopped: alive, never refunded | as above once it runs again |
| bst crash, `kill -9`, bga's `killpg` SIGKILL | bst's dead pid | the leak audit; no `kill_proc` runs, so its own-session sandboxes may still run (the Invariant's exception, measured 6 at ceiling 4; closed by `UX-2220`) |
| bst dies between read and acquire row, or between release row and write | nobody | lost, one token: lose, never mint |

```text
UX-2212    the switch, the launcher, the hash check
Files:     tools/jobserver/bst_patch.py, tools/bst_native_build_tracer.py, tools/bst_run_wrapped.py,
           bga/cli.py, tools/bga_snapshot.py, tools/dev_track_model.py, .github/workflows/ci.yml,
           docs/guides/cli.md, docs/guides/jobserver.md, tests/unit/test_the_bst_patch_refuses_moved_code.py
Size:      ~490 (bst_patch ~185, tracer ~55, run_wrapped ~10, cli + snapshot ~20, ci ~25, docs ~10, guard ~185)
Route:     bga side, bst_patch.launch(cmd, env): shutil.which(cmd[0], env PATH), realpath, first 4 KiB:
           `#!/abs/python` with no args, `#!/usr/bin/env pythonX[.Y]` (which in env PATH), or the
           trampoline `#!/bin/sh` whose line 2 shlex-splits to ['exec', PY, '$0', '$@'] (PY bare, "double"
           or 'single' quoted: pip and uv); the file holds `from buildstream._frontend import cli` on any
           line (uv puts a coding line first). Anything else (a shell or nix wrapper, an ELF, shebang args)
           exits 2: `bga: --bst-patch: <path> is not BuildStream's pip console script (<reason>); name the
           venv's bin/bst after --`. argv = [python, <abs>/tools/jobserver/bst_patch.py, *cmd[1:]].
           Tracer `--bst-patch {jobserver}` (bga capture run and bga snapshot pass it) refuses, exit 2, one
           line each: --jobserver off or absent, --jobserver-pool fixed (no PoolController, so no audit to
           bring a dead bst's tokens home), a command that is not bst, --plan (the Broker owns the audit and
           moves the vault into proxies every 0.1 s, starving the scheduler) and BGA_ADMISSION=1. A
           preflight runs that argv with BGA_BST_PATCH=check (30 s) before the pool opens; exit 2 is its
           line and nothing captured. The build's env adds BGA_BST_PATCH=jobserver and BGA_BST_PATCH_LEDGER;
           the vault is BST_TRACE_JOBSERVER, already there. Only the launch is rewritten, as the inhibitor's
           is: `Executing command:` keeps the user's argv (UX-29), every bst show / artifact log runs stock.
           bst side: the module body is imports and definitions, main() only under __name__ == "__main__"
           (the forkserver re-runs the file as __mp_main__). main() drops sys.path[0] only when its realpath
           is the script's own directory (PYTHONSAFEPATH puts PYTHONPATH's first entry there), imports the
           modules, and checks sha256(inspect.getsource) of 29 objects against a {name: digests} table read
           from pip 2.8.0 and 2.8.2 on 3.10-3.13 (one digest each today):
           Resources.reserve, .release; Queue.__init__, .harvest_jobs, ._job_done; BuildQueue (the class);
           Scheduler.__init__, .run, ._sched, ._sched_queue_jobs, .job_completed, ._connect_signals,
           .terminate, ._terminate_jobs_real, ._handle_exception, ._interrupt_event; Job.start, .terminate, .child_action, ._parent_child_completed;
           ElementJob.parent_complete; _signals.terminator, .terminator_handler, .suspendable,
           .suspend_handler; SandboxBuildBoxRun._run_buildbox (kill_proc); utils._kill_process_tree;
           App._interrupt_handler, App._global_exception_handler. A mismatch or an unreadable source: `bga: bst-patch: refused: <dotted
           name> moved on BuildStream <version>; nothing patched`, exit 2, before any setattr. Check mode
           then loads bst_scheduler.py by the same path loader and runs its selftest(): install() on a stub
           BuildQueue class of its own, then a TokenResources over a private pipe of 2 tokens writing to a
           scratch ledger in a temporary directory (acquire and release rows, start, the .acquires byte, a
           refused row), reserve x3, release x3, settle, the rows read back; exits 0, so the
           preflight imports and runs what install loads, on bst's interpreter. Else open the vault
           O_RDWR|O_NONBLOCK|O_CLOEXEC (not a FIFO: exit 2), bst_scheduler.install(vault_fd, ledger,
           audited) (this row's tests stub it), one line: `bga: bst-patch: jobserver live on BuildStream <v>;
           BuildQueue builders past the first take a token from <vault>; 29 hooked sources matched`,
           sys.argv = ["bst", *argv], sys.exit(cli()). dev_track_model.py's CONCURRENT gains
           tools/jobserver/bst_scheduler.py. CI, a job that runs on the pull request: Python 3.10 (uv) venvs
           with BuildStream 2.8.0 and 2.8.2, check mode through each venv's bin/bst, both exit 0 with the line.
Guard:     tests/unit/test_the_bst_patch_refuses_moved_code.py: a stub buildstream in tmp_path with the 29
           names, the digest table monkeypatched to its sources: install runs, one line names version and
           hooks; one function's source edited: exit 2 naming its dotted name, `__init__` not in
           BuildQueue.__dict__; source unreadable: exit 2; importing bst_patch as a module runs nothing
           (no open, no sys.path edit); sys.path[0] kept when it is not the script's directory; launch()
           resolves the shebang, env and three trampoline quotings and refuses a bash wrapper, an ELF and a
           script without the cli import, naming the path; switch absent: the launch argv is cmd; the five
           tracer refusals; the table holds exactly the names the Route lists; check mode's selftest leaves
           rows its scratch ledger reads back and the stub class wrapped. The 3.10 claim is the CI job's.
Mutation:  compare buildstream.__version__ against 2.8.0-2.8.2 instead of the digests: the moved-source case
           reds; also: a whitespace split of the trampoline (the quoted forms red)
Class:     product
Invariant: none - moves no token; check and install are one process, before cli() runs
Proof:     "is this the code the patch was read from?": getsource of the 29 objects this interpreter imported,
           read by the process that patches, before its first setattr; only the files on disk change it.
           "is this interpreter bst's?": the console script's shebang and cli import, read from the path
           which() resolves in bst's env PATH, then the preflight importing buildstream and running
           bst_scheduler's selftest in it. "is it live?": the one stderr line, printed only after install
           returned, by that process.
Model:     sonnet high (dev_track_model.py: a written Decision, no CONCURRENT path)
```

```text
UX-2213    the patched scheduler takes a builder slot as a vault token
Files:     tools/jobserver/bst_scheduler.py, tests/jobserver_harness.py,
           tests/unit/test_the_patched_scheduler_holds_one_token_per_job.py, docs/design/jobserver-protocol.md,
           .github/workflows/ci.yml
Size:      ~600 (bst_scheduler ~200, harness actor ~160, guard ~200, protocol ~15, ci ~20)
Route:     install() sets BuildQueue.__init__ = Queue.__init__ then self._resources = TokenResources(stock,
           scheduler), one proxy per BuildQueue; module body imports and definitions only. need =
           max(running - 1, 0). reserve(resources, exclusive, peek): stock.reserve first, False -> False;
           peek -> stock's answer and (running == 0 or held > need or FIONREAD > 0), nothing taken or armed
           (no 2.8.x caller); running == 0 -> running = 1, True (bst's implicit slot); held > need -> spend
           it, running += 1, True, no read, no row (its acquire is still open: bst holds it); else
           os.read(fd, 1): a byte -> held += 1 then its acquire row, running += 1, True; EAGAIN ->
           stock.release(resources) undoes the count, arm, False. An unexpected error in reserve propagates
           (the loop's handler reports a BUG and bst ends; the audit refunds). release(resources):
           stock.release, running -= 1, then never raises (one stderr line on any Exception, written by
           say(), which swallows OSError: bga gone leaves stderr a closed pipe, EPIPE): running == 0
           -> settle now; else queue settle once by call_soon. settle(): if scheduler._sched_handle is set
           and it has not deferred, call_soon itself once more (it then runs after that real_schedule's
           harvest); then while held > need one goes home: unbooked (its acquire refused) by a plain write;
           booked, row first, then byte; a refused row under BST_TRACE_JOBSERVER_AUDITED=1 keeps it to the
           audit (token.c's rule); a failed write is a lost token; settle never raises. Arm: only on
           starvation, never on the builders cap: loop.add_reader(fd, woken) unless armed on this loop;
           woken() removes the reader, clears it, calls scheduler._sched(); a later Scheduler.run's loop
           re-arms. Rows: acquire / release, tool bst-scheduler, pid getpid(), tokens 1, t, inv "", pidns
           "", start (/proc/self/stat less its timens boottime offset, absent unreadable), fifo dev:ino of the
           fd, element "" (the slot floats), framed as _io._ledger_frame, a .acquires byte after a landed
           acquire. selftest() for UX-2212's check mode. Protocol v7: the actor row, acquire/release
           writers, the pool section's "-1" as bst's floating slot under the patch, the killpg exception.
           CI: a patched capture of examples/13 on 2.8.2 reads bst-scheduler acquire rows and a balanced final.
Guard:     tests/unit/test_the_patched_scheduler_holds_one_token_per_job.py: the harness walk with the
           scheduler actor over 20 seeds x 300 steps, plus cases on a real FIFO, a real asyncio loop and a
           GNU make blocked on the vault (skipped only where no make is installed): a release then a
           harvest in one iteration spends the token with no vault read while make waits; vault empty (one
           build runs, the loop never stops with an element ready); a token returned while starved (one
           _sched, reader gone after); builders cap with tokens idle (no reader armed); job failed;
           SIGINT's terminate; os._exit mid-reserve and mid-settle (the audit refunds, nothing minted);
           a raise injected in release and in settle, with stderr a closed pipe (job_completed still runs,
           the loop stops); pool
           withdrawn to 0; its start equals audit._start_time(getpid()) and its frame _io._ledger_frame's.
Mutation:  settle drops the write home: the walk reds (quiescent sum short by one, no row); also: release
           writes home at once (the hand-off case reds), the first build takes a token, arming on the
           builders cap, the byte before the release row (a death between mints), release re-raising,
           say() letting BrokenPipeError out
Class:     product
Invariant: held >= need always and held == need after every settle, with refused-row tokens apart; in the
           pool V + P + H + U + D + O == pool at quiescence, bst a holder of its booked tokens; no byte
           written this process did not read. Seeded walk: tests/jobserver_harness.py drives the real
           TokenResources on its parked read, write, FIONREAD, call_soon and append beside the
           PoolController and the client and relay models: harvest, done ok / fail / skip / retry,
           SIGINT's terminate (each job TERMINATED through _job_done), suspend; faults: bst's death as
           terminator_handler's os._exit and as kill -9 at each park site of reserve, release and settle,
           then a zombie, reaped and its pid handed out (another start); ENOSPC and EFBIG on each append;
           EAGAIN on each read (a client won the byte) and write; the controller withdrawing to floor 0 and
           adding. --jobserver-pool fixed is no walk arm: UX-2212 refuses it.
Proof:     "does this reservation need a token?": running and held, changed only by reserve, release and
           settle on the loop thread (harvest_jobs in real_schedule, _job_done in _parent_child_completed,
           settle by call_soon); a call from another thread is a stderr line and no token move, never a raise.
           "do I hold one to give back?": held, pushed only after os.read returned a byte, popped only by
           settle before its write or by a reserve that spends it, never FIONREAD. "has a dead bst's token
           come home?": its open acquire rows on (pid, "", "", start) and the kernel's state for that pid;
           only bst's death changes the second, and the PoolController's audit (always present: fixed and
           --plan refused) refunds once it reads a zombie or no process; on SIGTERM that is after
           terminator_handler ran each sandbox's kill_proc (terminate, wait 15 s, kill the tree), all hashed.
           "is this reader mine to remove?": the loop it armed, set and cleared on the loop thread only. "is
           this the vault?": the fd's dev:ino, fstat'd at open; an open fd's file cannot change.
Model:     opus medium (dev_track_model.py, once UX-2212's CONCURRENT line has landed: the token client in
           bst's signal and teardown paths); before it lands the tool reads sonnet high, so launch after it
```

```text
UX-2211    MVP slice: the patched pool opens at its full width
Files:     bga/cli.py, tools/bga_snapshot.py, tools/bst_native_build_tracer.py, tools/jobserver/_io.py,
           tests/unit/test_the_patched_pool_seeds_its_full_width.py
Size:      ~80 (cli ~10, snapshot ~5, tracer ~8, _io ~5, guard ~50)
Route:     resolve_jobserver_ceiling(..., patched=False): patched auto seeds cores - 1 whatever --builders
           (cores - builders opens 16 builders on 16 cores at 0); _translate_capture_jobserver and
           take_snapshot pass patched when --bst-patch is given. opening_seed(..., patched=False): under the
           patch it clamps by capped_width(ceiling, share) - 1 instead of max-jobs - 1, since bst caps
           max-jobs at 8 (_context.py:529) and one element's width under-opens the builders' pool (16 cores
           opened at 7), floored at 0 (16 cores at share 0.05 opens at 0, never -1); the cgroup share
           (UX-1339), a typed seed, `n` and a plan behave as today, and the
           MemoryGate still gates every add. seed_bound reads "cgroup" when the share clamps, else none.
Guard:     tests/unit/test_the_patched_pool_seeds_its_full_width.py, through main's seam as
           test_the_auto_seed_opens_at_bsts_own_max_jobs.py does (run_traced_build's jobserver_seed, the seed
           the Pool opens at): 16 cores, --builders 16, max-jobs 8, --bst-patch -> 15 at share 1.0 and 7 at
           share 0.5, 0 at share 0.05; unpatched --builders 16 -> 0 and 0 (UX-858's cores - builders, unmoved);
           unpatched without --builders -> 7 and 3; a typed seed and `n` unchanged; take_snapshot passes the flag
Mutation:  keep the max-jobs clamp under the patch: the share-1.0 case reads 7 and reds; also: keep
           cores - builders (it reads 0), drop the floor (share 0.05 reads -1)
Class:     product
Invariant: 1 (a build running) + scheduler tokens + client tokens <= ceiling, from V + H <= pool <= ceiling - 1;
           the seeded walk is UX-2213's harness walk, which asserts it at every step
Proof:     "how wide does the vault open?": the seed main hands run_traced_build, computed once in bga's
           process from argv, cpu_count, max-jobs and the cgroup share before the pool opens, clamped by
           open_jobserver at n - 1; only the PoolController moves the pool afterwards, under its gates
           (a token the patched scheduler holds while an element is ready is out of its reach: `UX-2221`)
Model:     sonnet high (dev_track_model.py: a written Decision)
```

**Deferred out of the MVP:** admission drawing from the vault in unpatched runs (the rest of `UX-2211`);
`--plan`, `--jobserver-pool fixed` and `BGA_ADMISSION=1` under the patch (refused); wrapper commands and non-pip
`bst` (nix, distro shell wrappers: refused); raising `builders` to the ceiling (the user passes `--builders`; it
stays a cap on elements in flight); reusing a token whose release row was refused (kept to the audit);
by-element attribution of the scheduler's holds in `bga analyze` (`element` is empty); holding a dead bst's refund
until its own-session sandboxes are gone (bga as `PR_SET_CHILD_SUBREAPER`, `UX-2220`), which closes the Invariant's
exceptions (any death of bst that runs no `kill_proc`, and SIGTERM inside `Popen`); the PoolController withdrawing a
token the scheduler holds while elements are ready (`UX-2221`); remote execution charging no token (under `remote-execution` a build runs in `SandboxRemote` yet takes a
vault token, so remote builds are capped at the local ceiling and the tokens stand for no local CPU: under-use,
never a breach; the guide says so); `UX-2214`, `UX-2215`, `UX-2216`, the
guide section of `UX-2217`, `UX-2218`, `UX-2219`.

## Attacks

### Pass 1, on the first Decision (UX-1904)

Read against 2.8.0-2.8.2 and run on pip 2.8.2 (Python 3.13, plus 3.10.20, 3.11, 3.12 and 2.8.0 for the digests);
the repros are under `/tmp/claude-0/brk` (`sig/`, `race/`, `digests.py`).

1. signal · SIGTERM · Proof "SIGINT, SIGTERM and SIGTSTP are loop callbacks ... never inside them". **High.**
   `Scheduler.run` connects the loop's handlers (`scheduler.py:154`), then enters `_signals.suspendable` and
   `_signals.terminator` outermost (`:167`), which `signal.signal` SIGTSTP to `suspend_handler` and SIGTERM to
   `terminator_handler` over them. SIGTERM therefore runs on the loop thread at any bytecode, inside `reserve` or
   `release` too: each job's `kill_proc`, then `os._exit(-1)` (`_signals.py:75`); no `_job_done`, no release.
   Repro `sig/term.py` (real `Scheduler.run`, one stub job): handler at run time `terminator_handler`, exit 255,
   `_terminate_event` never called. `sig/term_after_prompt.py`: inside `scheduler.suspend()` SIGTERM is `SIG_DFL`
   (0); only after `resume()` is it `_sighandler_noop`, and then `_terminate_event` runs `_job_done`. Under bga bst
   is never interactive (stdout is `run_wrapped`'s pipe, `app.py:97`), so no prompt ever swaps it: every SIGTERM a
   capture sends (`bst_run_wrapped.py:219`, after the SIGINT grace) is `os._exit`. Wrong as written: the table's
   "terminated: SIGTERM" row; the walk's "SIGTERM queued as a loop callback at each step" (a path no capture
   takes); the read-to-row window, now every bytecode between `os.read` and the append (still lose, never mint,
   while the release stays row-then-byte). And the Invariant: `--jobserver-pool fixed` starts no `PoolController`
   (`lifecycle.py`, `spec.dynamic`), so no audit, and it is not refused - a SIGTERMed bst's tokens have no way home.
   Input for the guard: SIGTERM delivered as `terminator_handler` (an `os._exit` at each park site) under
   `--jobserver-pool dynamic` and `fixed`.
2. signal · SIGKILL of bst's group · `1 + scheduler tokens + client tokens <= ceiling`. **Medium.** `buildbox-run`
   is started with `start_new_session=True` (`_sandboxbuildboxrun.py:229`), so bga's last escalation,
   `killpg(bst, SIGKILL)` (`bst_run_wrapped.py:225`, reached when `terminator_handler`'s sequential `kill_proc`
   waits up to 15 s per job, `:196`, past the 30 s SIGTERM wait), leaves every sandbox running while the audit
   reads bst gone and refunds. Repro (bga's `_holder_is_gone`, a parent spawning `sh -c 'while :; do :; done'` as
   `_run_buildbox` does, then group-SIGKILLed): holder gone True; the child state R, ppid 1, utime 78 -> 178 ticks
   in 1 s. Deferred by the Decision, but the Invariant line states the bound without the exception and bga's own
   shutdown reaches it: the Invariant names it, or the refund waits until bst's orphaned descendants are gone
   (bga as `PR_SET_CHILD_SUBREAPER` sees them).
3. two orders · release then reserve · the lane's Motivation (one jobserver for builders and max-jobs). **Medium.**
   `_job_done`'s first line writes the byte home; `_assemble_done`, `job_completed`, a `call_soon`'d
   `real_schedule` and `_sched_queue_jobs` run before `harvest_jobs` reads, and a make waiting on the vault wins
   it. Repro `race/race_gap.py`: real GNU make 4.3 (4000 targets of `sleep 0.02`, `-j` on the vault pair), pool 8,
   the proxy holding 4, 60 release-then-reserve rounds, loop-thread work between them 0 / 1 / 5 / 20 ms: taken at
   once 54-58 / 3 / 0 / 0 of 60, median starved wait 114-220 / 79 / 74 / 59 ms (compile jobs, not 20 ms sleeps,
   make that seconds). No invariant breaks; bst's builders drift to the free slot plus what makes hand back. Input:
   release with the ready heap non-empty keeps the token for the next harvest (owed, spent before any read, the
   rest written by a `call_soon` after `real_schedule`), so `held == max(running - 1, 0)` holds at each loop
   iteration's end rather than at each release.
4. capacity edge · the seed · UX-2211's Proof "computed once ... nothing else writes it". **Medium.**
   `opening_seed` (`_io.py:548`) still clamps auto with no plan to max-jobs - 1 (`tracer.py:12297-12299`), and
   bst's max-jobs is the CPU count capped at 8 (`_context.py:529`). Measured: 16 cores, `--builders 16` ->
   `resolve_jobserver_ceiling` today `('auto', 16, 0)`, the patch's 15, then `opening_seed(15, 8, "auto")` = 7:
   the vault opens at 7, so 8 builds and no make job past them until the controller adds. The guard asserts
   `resolve_jobserver_ceiling`'s tuple, a proxy for the width the `Pool` opens; its mutation reds while the vault
   opens at 7. Input: assert the seed the `Pool` is built with, with max-jobs 8 and a cgroup share below 1.
5. mode never run · Python 3.10 · Route "every tools/jobserver/bst_*.py parses at feature_version (3, 10)".
   **Medium.** `ast.parse(..., feature_version=(3, 10))` accepts PEP 701 f-strings (`f"{x["a"]}"`, a backslash in
   the expression) on 3.12 and 3.13, rejects them on 3.11; CI's pull-request cell is 3.12. `sys.stdlib_module_names`
   read on 3.11+ admits `tomllib`; neither sees 3.11 APIs (`hashlib.file_digest`, `datetime.UTC`). Check mode
   exits 0 after the digests, before `bst_scheduler.py` is loaded, so the preflight never imports what `install`
   loads: a 3.10-broken `bst_scheduler.py` passes it and fails after the pool opened. Input: the CI step runs check
   and install on a 3.10 venv (`uv python install 3.10` worked here), and check mode loads `bst_scheduler.py`.
6. hash bypass · the 10 digests · Proof "is this the code the patch was read from?". **Medium.** The Proof and the
   table read code no digest pins: `_signals.terminator` / `suspendable` / `terminator_handler` (attack 1 is this
   gap, live with all 10 matching), `Scheduler._connect_signals`, `Scheduler.job_completed` (the one
   `_active_jobs.remove` and the `_sched` after a release), `_sched_queue_jobs` (where and how often harvest runs),
   `Job.start` (`run_in_executor`, then `_parent_child_completed`: the only road to `_job_done`), `Job.terminate`
   and `Job.child_action` (how TERMINATED arrives), `Scheduler.__init__` (the stock). Identical across
   2.8.0-2.8.2 (`git diff --stat`), so a later release that moves any of them passes. The 10 digests measured equal
   on 3.10.20, 3.11, 3.12, 3.13 and on 2.8.0 / 2.8.2 (no false refusal). Input: hash these, or the Proof claims
   only what the hashes pin.
7. failed write · a raise in `release` · the Invariant's "goes back once by its release". **Medium.** `release`
   is `_job_done`'s first line; a raise escapes `parent_complete` before `job_completed` (`job.py:301-302`), the
   job stays in `_active_jobs`, `self._task` keeps the failed task referenced so the loop never reports it, and
   `real_schedule` never stops the loop. Repro `sig/raise_in_release.py` (real `Scheduler.run` and
   `Job._parent_child_completed`): after 5 s the loop runs, 1 job active, `terminated` False, the exception handler
   never called - bst hangs silently holding its tokens. The Route's thread-ident check ("raises on any other") is
   such a raise; any non-OSError on the row path is another. Input: `release` never raises (one stderr line, then
   on); a `reserve` raise reaches the loop's handler and terminates, a `release` raise must not hang.
8. identity · the forkserver · Rejected "PYTHONPATH/sitecustomize ... reaches every python bst spawns". **Low.**
   `Scheduler.__init__` runs `multiprocessing.forkserver.ensure_running()` (`scheduler.py:119`), whose preload
   runs `__main__`'s file again as `__mp_main__` in a fresh interpreter, and plugins' `blocking_activity`
   processes fork from it. Repro: `MODULE TOP LEVEL RAN as __mp_main__` from `sig/term.py`. Module-level work in
   `bst_patch.py` (a vault open, the path load, a `sys.path` edit, `main()` outside `__name__ == "__main__"`) runs
   there with `BGA_BST_PATCH` set. Input: the module body is imports and definitions only.
9. mode · `PYTHONSAFEPATH=1` · Route "drop sys.path[0] (its own directory) first". **Low.** Under it (3.11+)
   `sys.path[0]` is the first `PYTHONPATH` entry (measured `['.../plugins', '.../python313.zip']`), so a plugin
   directory there is dropped. Input: drop it only when it is the script's directory.
10. parse · the trampoline · Route "`'''exec' <python> "$0" "$@"`". **Low.** The python is bare (pip, a 140-byte
    path), double-quoted (pip, a space) or single-quoted (uv, a space), all generated here; uv's short form puts
    `# -*- coding: utf-8 -*-` before the import. A whitespace split refuses a real venv as "not BuildStream's pip
    console script" - safe, misnamed. Input: the three forms.

Held under attack: no stop with an element ready (EAGAIN only at `running >= 1`, a build in `_active_jobs`:
harvest reserves before it pops and `_start_job` runs in the same `real_schedule`; BuildQueue's `_max_retries` is
0; interactive retry only enqueues; quit skips the imperative BuildQueue; continue, casd death and SIGINT reach
`_job_done`); two releases in one iteration and a release beside a reserve (one thread); the pool at floor 0 (the
controller reads vault bytes only, so pool >= H; one build on the free slot); a stopped bst (`_holder_is_gone`
False at state T, True at Z and reaped, measured); the key `(pid, "", "", start)`; EFBIG (CPython ignores
SIGXFSZ: at `ulimit -f 1` a 4096-byte append wrote 1024, then errno 27, a refused row); two `Scheduler.run` per
`bst build` with a remote cache (`_stream.py:214`, then the build's), the BuildQueue in the second alone.

### Pass 2, on Decision v2 (3f8c02c83)

Pass 1, re-run against v2's route: 1 closed (SIGTERM modelled as `terminator_handler`'s `os._exit`, the walk
kills at each park site, fixed and `--plan` refused; one residual below as 11); 2 closed by naming (the killpg
exception); 3 closed by trace: a release queues settle S before `job_completed` queues `real_schedule` R; S
runs first, sees `_sched_handle` set and requeues S' behind R (FIFO), so R spends the token with no vault read;
when running reaches 0 with R pending, settle-now defers behind R too, and no S' is left queued past the
iteration whose R stops the loop (a stop needs no active job, so running 0, so settle ran or was queued behind R);
4 closed for the patched case (12 below is its guard's unpatched case); 5 closed (a 3.10 CI job runs check mode,
which loads `bst_scheduler.py`; 15 below); 6 closed for the 2.8 line: the listed set measured equal on 3.10.20,
3.11, 3.12, 3.13 and 2.8.0 / 2.8.2 (one digest each); 7 closed (14 below); 8, 9 closed; 10 closed: `shlex.split`
of line 2 gives `['exec', PY, '$0', '$@']` for the bare, double- and single-quoted trampolines generated in pass 1,
and uv's short form has the cli import on line 4.

11. signal · SIGTERM inside `_run_buildbox`'s Popen · the Invariant ("except after bga's killpg SIGKILL") and the
    table ("after the sandboxes' kill_proc ended"). **Medium, new.** `_run_buildbox` pushes
    `terminator(kill_proc)` before `process = subprocess.Popen(...)` binds (`_sandboxbuildboxrun.py:221-229`);
    a SIGTERM while Popen runs makes `kill_proc` raise NameError, which `terminator_handler` prints and passes,
    then `os._exit`: the child already forked lives on in its own session while the audit refunds. Repro
    `sig/term_popen_window.py` (real 2.8.2 `_signals` and `SandboxBuildBoxRun._run_buildbox` in a job thread,
    Popen paused 0.5 s after the fork): exit 255, `NameError: cannot access free variable 'process'`, the child
    state R, ppid 1, its own sid, utime 68 -> 168 ticks in 1 s. The window is each sandbox command's fork to
    exec. Beside it, a suspect: `kill_proc` kills the tree only when buildbox-run outlives 15 s of SIGTERM; one
    that exits sooner leaves bwrap's children to buildbox-run's own handling (not read: no buildbox source).
    Input: the Invariant's exception names SIGTERM's Popen window, or the refund waits for bst's descendants.
12. guard · UX-2211's unpatched case · its Proof "how wide does the vault open?". **Medium, new.** "16 cores,
    `--builders 16`, max-jobs 8 ... unpatched -> 7 and 3" is not what the code gives: measured
    `resolve_jobserver_ceiling` seed 0 (cores - builders), then `opening_seed` 0 at share 1.0 and 0 at 0.5; 7
    and 3 are the case without `--builders` (seed 15). An implementer making the guard green moves the
    unpatched seed off UX-858's cores - builders. Input: unpatched with `--builders 16` -> 0 and 0, without ->
    7 and 3.
13. capacity edge · the patched clamp · UX-2211's Invariant. **Low, new.** `capped_width(ceiling, share) - 1`
    is -1 when share < 1 / ceiling (16 cores, share 0.05: measured `capped_width(16, 0.05) - 1` = -1); today's
    max-jobs clamp floors at 0, the v2 text does not, and `open_jobserver(min(-1, n - 1))` puts -1 tokens,
    which its readable check refuses, ending the capture. Input: share 0.05 on 16 cores opens at 0.
14. failed write · the stderr line of never-raise · Invariant "release never raises". **Low, new.** The one line
    goes to bst's stderr, `run_wrapped`'s pipe; with bga gone (its reader closed) the write raises
    BrokenPipeError (CPython ignores SIGPIPE) inside the handler that was to swallow the first error, which is
    pass 1's attack 7 again: `job_completed` skipped, the loop never stops. Input: release and settle with
    stderr a closed pipe.
15. mode · check mode's selftest · Proof "the preflight imports and runs what install loads". **Low, new.**
    selftest runs with no ledger, so the row path (the frame, `/proc/self/stat` less the timens offset, the
    `.acquires` byte, the refused-row branches) never runs on the 3.10 interpreter before the build, nor does
    `install`'s `BuildQueue.__init__` wrap. Input: selftest writes its rows to a temporary ledger and installs
    on a stub BuildQueue class.
16. hash set · count and reach · UX-2212's Route. **Low, new.** The list names 26 objects (counted, and all 26
    hash on every interpreter above); the text, the live line and the guard say 25. The Route's "an unexpected
    error in reserve propagates (the loop's handler reports a BUG and bst ends)" reads
    `Scheduler._handle_exception` and `App._global_exception_handler` (`sys.excepthook`, `app.py:256`, which
    calls `stream.terminate()`), and the table's SIGINT row reads `Scheduler._interrupt_event`: none hashed.
17. mode · remote execution · the token-owner premise. **Low, new.** With `remote-execution` configured the
    BuildQueue job runs in `SandboxRemote`, no local sandbox or implicit slot, yet takes a vault token: remote
    builds are capped at the local ceiling and the tokens stand for no local CPU. Under-use, not a breach.
    Input: refuse the patch, or charge no token, when the project's sandbox is remote.

Held under attack, pass 2: the settle orders above (two builds ending in one iteration, the last build ending
with R pending, a release under `terminated`, the builders cap refusing the spend); held >= need through
reserve, spend, read, release and settle; spend with refused-row tokens apart (open acquire rows equal booked
held plus kept); `os._exit` between release and settle (the booked unsettled tokens' acquires are open, the
audit refunds them; an unbooked one is lost, never minted); the audit always present once fixed and `--plan`
are refused (`Pool._open` starts the controller's audit whenever `spec.dynamic` and no plan).

## Out of Scope

Building BuildStream from source and the upstream proposal (`UX-2219`); casd's nested-execution pool (`UX-2218`).

## Acceptance Test

The Decision names Files, a Guard, a Mutation and a `Proof:` per route row, and `dev_breaker_due.py --design`
reads the lane's `## Attacks` with no open High (container).

## Outcome (UX-2210 design, 2026-12-15)

**Premise:** held. One Decision with `Proof:` per route row, the breaker's attacks in `## Attacks`, and the code after
the design (`0b7543d5a` precedes the launcher `7b54da8bf`). The Decision is v2.1 (`0b7543d5a`), after three breaker runs.

### The design passes, measured

```text
$ python3 tools/dev_breaker_due.py --design docs/backlog/scenarios/UX-2210-*.md
designed
```

| Pass | Attacked | Commit | Result |
|---|---|---|---|
| breaker pass 1 | Decision v1 | `1615d714b` (`## Attacks`) | 1 High, answered in Decision v2 (`3f8c02c83`) |
| breaker pass 2 | Decision v2 | `68b3bcc4e` | 0 High; 2 Medium, 5 Low, folded in Decision v2.1 (`0b7543d5a`) |
| merged-head breaker | `a75507c63`, task files closed | filed | 0 High; 2 Medium, 2 Low filed as `UX-2220`..`UX-2223`, named in the Invariant and Proof |

The four filed rows: `UX-2220` (a dead bst's refund waits for its own session's sandboxes), `UX-2221` (the pool
controller can withdraw a token the scheduler holds), `UX-2222` (the ledger never joins a scheduler row to an
element), `UX-2223` (a patched capture says so in its run context).

### The close, measured

The build's rows close as `UX-2212` (launcher), `UX-2213` (scheduler hook) and `UX-2211` (the seed, MVP slice
only, `d6e50eb8f`). Their Outcomes carry the measurements.

### Mutation table

| row | mutation | result |
|---|---|---|
| UX-2212 | compare `buildstream.__version__` instead of the digests | red: the moved-source case runs patched |
| UX-2213 | settle drops the write home | red: the walk's quiescent sum is short by one |
| UX-2211 | keep the max-jobs clamp under the patch | red: the share-1.0 case reads 7 |

The design itself moves no code; each route row's mutation was run in its track (the rows' Outcomes paste them).

### Deviation

None from the Decision's Route. The shape header says `mechanical` while the lane ran as a systems design (`UX-1904`);
the header is left as filed.
