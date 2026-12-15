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

## Out of Scope

Building BuildStream from source and the upstream proposal (`UX-2219`); casd's nested-execution pool (`UX-2218`).

## Acceptance Test

The Decision names Files, a Guard, a Mutation and a `Proof:` per route row, and `dev_breaker_due.py --design`
reads the lane's `## Attacks` with no open High (container).
