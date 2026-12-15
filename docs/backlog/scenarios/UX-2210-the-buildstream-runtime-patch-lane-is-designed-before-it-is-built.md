# UX-2210: the BuildStream runtime-patch lane is designed before it is built

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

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

v1 (MVP, Ruslan 2026-12-15: UX-2211's slice, UX-2212, UX-2213). Read from BuildStream 2.8.0-2.8.2's
`_scheduler/` (byte-identical across the three in the files hooked) and bga's tracer, pool and protocol v6.

```text
Route:     a stdlib-only pair under tools/jobserver/, run by bst's own interpreter as its script, hashes
           10 hooked sources and only then wraps BuildQueue.__init__, so the build queue's _resources is
           a proxy: a reservation past bst's one floating implicit slot reads one vault byte
           non-blocking, its release writes one back. Under the patch the vault opens at its full
           lendable width ceiling - 1 (not cores - builders); admission and the Broker are refused.
Rejected:  patching Resources.reserve/release (CacheQueryQueue reserves the same [PROCESS, CACHE] on
           the same instance: cache queries would take CPU tokens); copying harvest_jobs/_job_done
           (bodies to keep in step; the proxy needs only their call sites, which the hashes pin); every
           builder a token, seed at ceiling (pool floor 0 or one leaked token and _sched sees no active
           job and stops the loop with elements ready: bst ends as if done); PYTHONPATH/sitecustomize
           into the console script (reaches every python bst spawns); importing bga inside bst (bga
           needs 3.11, bst 3.10, two dependency sets); a __version__ compare (a moved function passes);
           a blocking read in a job thread (holds an executor worker, loses heap order); an atexit
           write-back (a second return path beside the audit: a refused release row plus a write mints).
Files:     tools/jobserver/bst_patch.py, tools/jobserver/bst_scheduler.py, tools/bst_native_build_tracer.py,
           tools/bst_run_wrapped.py, bga/cli.py, tools/bga_snapshot.py, tools/dev_track_model.py,
           tests/jobserver_harness.py, tests/unit/test_the_bst_patch_refuses_moved_code.py,
           tests/unit/test_the_patched_scheduler_holds_one_token_per_job.py,
           tests/unit/test_the_patched_pool_seeds_its_full_width.py, docs/design/jobserver-protocol.md,
           docs/guides/cli.md, docs/guides/jobserver.md, .github/workflows/ci.yml
Size:      ~1060 over three tracks (below)
Guard:     one per row below; the shared one is test_the_patched_scheduler_holds_one_token_per_job.py
Mutation:  per row below
Class:     product (R5)
Invariant: every byte the scheduler reads from the vault goes back once - by its release, or by the
           leak audit once bst's pid is gone - and 1 + scheduler tokens + client tokens <= ceiling
Proof:     per row below; every answer is state only bst's loop thread or the kernel changes
Split:     UX-2211 slice || UX-2212, then UX-2213 (it needs UX-2212's loader and CONCURRENT line); the
           breaker attacks this Decision first and its list lands as ## Attacks (UX-1904)
Question:  none
```

**Token owner per state** (one builder token = the implicit slot of that sandbox's top client):

| State | Holder | How it goes home |
|---|---|---|
| ready, pending, cache query | none: no token; CacheQueryQueue, fetch, pull, push, track keep stock | - |
| first build while none runs | none: bst's implicit slot, which floats to whichever build is left | - |
| reserved, staging, sandbox, commit, retry | bst's pid (`tool` `bst-scheduler`); a retry keeps it | its release |
| OK, SKIPPED, FAIL, PERM_FAIL | - | `_job_done`'s first line: row, then byte |
| terminated: SIGTERM, SIGINT's terminate, casd died | - | TERMINATED runs the same `_job_done` |
| SIGTSTP, SIGINT's prompt (suspended) | bst, stopped: alive, never refunded | on resume, as above |
| bst crash, `os._exit`, `kill -9` | bst's dead pid | the controller's leak audit once the pid is a zombie or gone |
| killed between read and acquire row, or release row and write | nobody | lost, one token, the protocol's existing window |

```text
UX-2212    the switch, the launcher, the hash check
Files:     tools/jobserver/bst_patch.py, tools/bst_native_build_tracer.py, tools/bst_run_wrapped.py,
           bga/cli.py, tools/bga_snapshot.py, tools/dev_track_model.py, .github/workflows/ci.yml,
           docs/guides/cli.md, docs/guides/jobserver.md, tests/unit/test_the_bst_patch_refuses_moved_code.py
Size:      ~450 (bst_patch ~170, tracer ~50, run_wrapped ~10, cli + snapshot ~20, ci ~15, docs ~10, guard ~175)
Route:     bga side, bst_patch.launch(cmd, env): shutil.which(cmd[0], env PATH), realpath, first 4 KiB:
           `#!/abs/python` with no args, `#!/usr/bin/env pythonX[.Y]` (which in env PATH), or pip's long-path
           trampoline (`#!/bin/sh` then `'''exec' <python> "$0" "$@"`), and the file holds
           `from buildstream._frontend import cli`; anything else (a shell or nix wrapper, an ELF, shebang
           args) exits 2: `bga: --bst-patch: <path> is not BuildStream's pip console script (<reason>);
           name the venv's bin/bst after --`. argv = [python, <abs>/tools/jobserver/bst_patch.py, *cmd[1:]].
           Tracer `--bst-patch {jobserver}` (bga capture run and bga snapshot pass it): refuses, exit 2, one
           line each, --jobserver off or absent, a command that is not bst, --plan (the Broker moves the
           vault into proxies every 0.1 s and starves the scheduler) and BGA_ADMISSION=1; then a preflight
           runs that argv with BGA_BST_PATCH=check (30 s) before the pool opens - exit 2 is its line and
           nothing captured. The build's env adds BGA_BST_PATCH=jobserver and BGA_BST_PATCH_LEDGER (the
           captured ledger); the vault is BST_TRACE_JOBSERVER, already there. Only the launch is rewritten,
           as the inhibitor's is: run_wrapped's `Executing command:` keeps the user's argv (UX-29), the
           direct Popen path too, and every bst show / artifact log preflight runs stock.
           bst side, main(): drop sys.path[0] (its own directory) first; import the modules; sha256 of
           inspect.getsource for Resources.reserve, Resources.release, Queue.__init__, Queue.harvest_jobs,
           Queue._job_done, BuildQueue (the class), Scheduler.run, Scheduler._sched,
           Job._parent_child_completed, ElementJob.parent_complete against one digest each, read from pip
           2.8.0 and 2.8.2 (job.py's comma sits in Job.message, not hashed). A mismatch or an unreadable
           source: `bga: bst-patch: refused: <dotted name> moved on BuildStream <version>; nothing patched`,
           exit 2, before any setattr; check mode exits 0 there. Else open the vault
           O_RDWR|O_NONBLOCK|O_CLOEXEC (not a FIFO: exit 2), bst_scheduler.install(...), one line:
           `bga: bst-patch: jobserver live on BuildStream <v>; BuildQueue builders past the first take a
           token from <vault>; 10 hooked sources matched`, sys.argv = ["bst", *argv], sys.exit(cli()).
           install is loaded by path from its own directory, (vault_fd, ledger, audited) -> the hook text;
           this row's tests stub it. dev_track_model.py's CONCURRENT gains tools/jobserver/bst_scheduler.py.
           CI: BuildStream 2.8.0 and 2.8.2 in two venvs, check mode through each bin/bst, both exit 0
           with the line.
Guard:     tests/unit/test_the_bst_patch_refuses_moved_code.py: a stub buildstream in tmp_path with the 10
           names, the digest table monkeypatched to its sources: install runs, one line names version and
           hooks; one function's source edited: exit 2 naming its dotted name, `__init__` not in
           BuildQueue.__dict__; source unreadable: exit 2; launch() resolves the three shebang forms and
           refuses a bash wrapper, an ELF and a script without the cli import, naming the path; switch absent:
           the launch argv is cmd; the four tracer refusals; every tools/jobserver/bst_*.py parses at
           feature_version (3, 10) and imports only sys.stdlib_module_names.
Mutation:  compare buildstream.__version__ against 2.8.0-2.8.2 instead of the digests: the moved-source case reds
Class:     product
Invariant: none - moves no token; check and install are one process, before cli() runs
Proof:     "is this the code the patch was read from?": getsource of the 10 objects this interpreter imported,
           read by the process that patches, before its first setattr; only the files on disk change it.
           "is this interpreter bst's?": the console script's shebang and cli import, read from the path
           which() resolves in bst's env PATH, then the preflight importing buildstream in it. "is it live?":
           the one stderr line, printed only after install returned, by that process.
Model:     sonnet high (dev_track_model.py: a written Decision, no CONCURRENT path)
```

```text
UX-2213    the patched scheduler takes a builder slot as a vault token
Files:     tools/jobserver/bst_scheduler.py, tests/jobserver_harness.py,
           tests/unit/test_the_patched_scheduler_holds_one_token_per_job.py, docs/design/jobserver-protocol.md,
           .github/workflows/ci.yml
Size:      ~555 (bst_scheduler ~170, harness actor ~150, guard ~200, protocol ~15, ci ~20)
Route:     install() sets BuildQueue.__init__ = Queue.__init__ then self._resources = TokenResources(stock),
           one proxy per BuildQueue. reserve(resources, exclusive, peek): stock.reserve first, False -> False;
           peek -> stock's answer and (running == 0 or FIONREAD > 0), nothing taken or armed (no 2.8.x caller);
           running == 0 -> running = 1, True (bst's implicit slot); else os.read(fd, 1): a byte -> held += 1
           and its acquire row, running += 1, True; EAGAIN -> stock.release(resources) undoes the count, arm,
           False. release(resources): stock.release, running -= 1; while held > max(running - 1, 0) one goes
           home: an unbooked byte (its acquire refused) by a plain write; a booked one row first, then byte;
           a refused row under BST_TRACE_JOBSERVER_AUDITED=1 keeps it, to the audit at bst's exit (token.c's
           rule), else writes it; a failed write is a lost token; each says one stderr line. Arm: only on
           starvation, never on the builders cap: loop.add_reader(fd, woken) unless armed on this loop;
           woken() removes the reader, clears it, calls scheduler._sched(); a later Scheduler.run's new loop
           re-arms, the closed loop's selector drops the old. Rows: acquire / release, tool bst-scheduler,
           pid getpid(), tokens 1, t, inv "", pidns "", start (/proc/self/stat less its timens boottime
           offset, absent unreadable), fifo dev:ino of the fd, element "" (the slot floats, so no element),
           framed as _io._ledger_frame, a .acquires byte after a landed acquire. Protocol v7: the actor row,
           acquire/release writers, the pool section's "-1" as bst's floating slot under the patch.
           CI: a patched capture of examples/13 on 2.8.2 reads bst-scheduler acquire rows and a balanced final.
Guard:     tests/unit/test_the_patched_scheduler_holds_one_token_per_job.py: the harness walk with the
           scheduler actor over 20 seeds x 300 steps, plus cases on a real FIFO and asyncio loop: vault empty
           (one build runs, the loop never stops with an element ready), one token, a token returned while
           starved (one _sched, reader gone after), builders cap with tokens idle (no reader armed), job
           failed, cancelled, SIGTERM mid-job, pool withdrawn to 0; its start equals audit._start_time(getpid())
           and its frame _io._ledger_frame's, the two copies bga cannot share into bst's interpreter.
Mutation:  release decrements running without writing the byte back: the walk reds (quiescent sum short by
           one, no row); also: the first build takes a token (held == running), arming on the builders cap,
           the byte before the release row (a kill between mints)
Class:     product
Invariant: at every reserve and release, held == max(running - 1, 0), with refused-row tokens counted apart;
           in the pool V + P + H + U + D + O == pool at quiescence, bst a holder of its booked tokens; no byte
           written this process did not read. Seeded walk: tests/jobserver_harness.py drives the real
           TokenResources on its parked read, write, FIONREAD and append beside the PoolController and the
           client and relay models: harvest, done ok / fail / skip / retry, terminate all, suspend; faults:
           bst killed -9 at each park site, then a zombie, reaped and its pid handed out (another start);
           ENOSPC and EFBIG on each append; EAGAIN on each read (a client won the byte) and write; the
           controller withdrawing to floor 0 and adding; SIGTERM queued as a loop callback at each step.
Proof:     "does this reservation need a token?": the proxy's running, changed only by its reserve and
           release on the loop thread (harvest_jobs in real_schedule, _job_done in _parent_child_completed;
           the proxy keeps the first caller's thread ident and raises on any other). "do I hold one to give
           back?": held, pushed only after os.read returned a byte, popped only before its write, never
           FIONREAD. "is the holder gone?": bst's pid and starttime in the kernel, changed only by bst's
           death; bga or systemd-inhibit is its parent, so it is a zombie, read as gone, until reaped, and a
           reuse has another start. "is this reader mine to remove?": the loop it armed, set and cleared on
           the loop thread only. "is this the vault?": the fd's dev:ino, fstat'd at open; an open fd's file
           cannot change. SIGINT, SIGTERM and SIGTSTP are loop callbacks while reserve and release can run
           (Scheduler.run connects them before _sched), never an exception inside them.
Model:     opus medium (dev_track_model.py, once UX-2212's CONCURRENT line has landed: the token client in
           bst's signal and teardown paths); before it lands the tool reads sonnet high, so launch after it
```

```text
UX-2211    MVP slice: the patched pool opens at its full width
Files:     bga/cli.py, tools/bga_snapshot.py, tests/unit/test_the_patched_pool_seeds_its_full_width.py
Size:      ~60 (cli ~10, snapshot ~5, guard ~45)
Route:     resolve_jobserver_ceiling(..., patched=False): patched auto seeds cores - 1 whatever --builders,
           since builders now draw from the vault (cores - builders opens 16 builders on 16 cores at 0: one
           build at a time); `n` already seeds ceiling - 1; a typed seed stays the user's; opening_seed's
           max-jobs and cgroup clamps stay (UX-1283, UX-1339). _translate_capture_jobserver and take_snapshot
           pass patched when --bst-patch is given. The seed is ceiling - 1, not ceiling: bst's floating slot
           is the one implicit slot the protocol's "-1" names, and open_jobserver and PoolController clamp
           there. The admission FIFO is off by UX-2212's refusal.
Guard:     tests/unit/test_the_patched_pool_seeds_its_full_width.py: patched auto, --builders 16, 16 cores ->
           (auto, 16, 15); unpatched -> seed 0; `n` and a typed seed unchanged; take_snapshot passes the flag
Mutation:  keep cores - builders under the patch: the 16-on-16 case reds
Class:     product
Invariant: 1 (a build running) + scheduler tokens + client tokens <= ceiling, from V + H <= pool <= ceiling - 1;
           the seeded walk is UX-2213's harness walk, which asserts it at every step
Proof:     "how wide does the vault open?": resolve_jobserver_ceiling's seed, computed once in bga's process
           from argv and cpu_count before the pool opens, clamped by open_jobserver at n - 1; nothing else writes it
Model:     sonnet high (dev_track_model.py: a written Decision)
```

**Deferred out of the MVP:** admission drawing from the vault in unpatched runs (the rest of `UX-2211`);
`--plan` and `BGA_ADMISSION=1` under the patch (refused); wrapper commands and non-pip `bst` (nix, distro shell
wrappers: refused); raising `builders` to the ceiling (the user passes `--builders`; it stays a cap on elements
in flight); reusing a token whose release row was refused (kept to the audit); by-element attribution of the
scheduler's holds in `bga analyze` (`element` is empty); sandboxes orphaned by a `kill -9` of bst still run after
the audit refunds its tokens, past the ceiling until they exit; `UX-2214`, `UX-2215`, `UX-2216`, the guide
section of `UX-2217`, `UX-2218`, `UX-2219`.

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

## Out of Scope

Building BuildStream from source and the upstream proposal (`UX-2219`); casd's nested-execution pool (`UX-2218`).

## Acceptance Test

The Decision names Files, a Guard, a Mutation and a `Proof:` per route row, and `dev_breaker_due.py --design`
reads the lane's `## Attacks` with no open High (container).
