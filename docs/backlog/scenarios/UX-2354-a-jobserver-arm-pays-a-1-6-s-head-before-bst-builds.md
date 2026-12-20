# UX-2354: a jobserver arm pays a 1.6 s head before bst builds anything

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** lane Q's reading, bga-bench run 50519651313 (CodSpeed x64, 8 CPUs, 2026-12-19); lane R's run 50434144593 read ~1.8 s for the patched arm | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** `test_a_capture_prints_its_steps_before_bst.py` (track A)

## Motivation

Every jobserver arm starts building about 1.6 s after an `off` arm does, and on a 45 s graph that head is most of the
gap `UX-2009`'s acceptance reads:

```text
$ graviton_arms.sh mixed   (examples/13, --builders 32, 3 repeats; head = capture start to bst's first build)
off32     wall 45.00 45.33 45.85   head 0.6 0.5 0.5
auto32    wall 48.31 47.44 47.37   head 2.1 2.1 2.2
patched32 wall 49.58 49.59 49.36   head 2.4 2.3 2.4
$ graviton_arms.sh grant   (examples/21)
off       head 0.9 0.5 0.5    auto  head 1.9 2.0 1.9    patched head 2.1 2.2
```

Wall less head, `auto32` reads 45.34 against `off32`'s 44.83 (ranges overlap); with it, +4.7%.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py` (what the jobserver modes run before bst: `bst show`, the plan, the
preflights), `tools/jobserver/lifecycle.py`
guards: head of an auto arm against an off arm on the same fixture
gap: the jobserver modes run setup serially before bst starts
track: judgement: measure which step costs the head, then overlap it with bst's own startup or skip it when unused

## Decision

The architect's, 2026-12-20, on main 5e09bdf53 (round 235, lane F). Measured in one container (4 cores, bst 2.8.2):
`examples/13-mixed-graph` copied with every unit cut to 100 lines (the same 27 elements and graph; the head reads no
unit), `--builders 32`, a cold cache each build, 3 interleaved repeats, the capture run in-process under a 5 ms stack
sampler and a subprocess audit hook (`/tmp/claude-0/ux2354/{prof,drive,steps}.py`, uncommitted). Head is the
graviton's: capture start to bst's first ` START ` line, its `START Build` core activity ~0.2 s after exec.

```text
step, median of 3 (s)                    off     auto
interpreter + imports                    0.20    0.18
bst show, one call                       -       1.27    (0.92-1.31)
parse of the show                        -       0.10
cc hook.so                               0.40    0.36
shim self-test                           0.07    0.05
cc -static bga-token                     -       0.74    (0.73-0.99)
cc jsgate.so                             -       0.43    (0.41-0.47)
bst exec -> first START                  0.24    0.19
HEAD                                     0.95    3.42    gap 2.47 (0.89-1.02 against 2.93-3.80)
capture -> first sandbox build START     2.61    5.01    gap 2.40
```

The auto-only steps sum to 2.54 s against a 2.47 s gap: the show and two compiles are the head. bst's exec to its
first sandbox is 1.77-1.84 s alone; with the show and both compiles started beside it (plain bst, `conc2.sh`, 3 runs)
all three finish at 1.68-1.93 s and the first sandbox starts at 2.27-2.49 s - inside bst's startup with 0.4-0.6 s to
spare, at ~0.5 s of contention on bst's first sandbox on 4 cores.

v3 reading, same fixture and container, with the wheel's prebuilt binaries in place: `prebuilt.build` into a
directory that `prebuilt.PREBUILT_DIR` points at, which is what a `BGA_HOOK=prebuilt` wheel carries. Command:
`UX_PREBUILT=/tmp/claude-0/ux2354/natcache drive.py A<arm> <i> <arm>`, 3 repeats. Result: no `cc` runs in either
arm. off head 0.61 0.60 0.51; auto 2.09 2.59 2.92. auto's path is now the show (1.45 1.91 2.26 s, slower than v1's
reading: another agent loaded the box), its parse (~0.1 s), and the self-test.

```text
Amended:   v3 (the architect's, after breaker pass 2's two Highs: the reshape, UX-1905). The user cache is gone and
           the pool is never resized. Answers to pass 2:
             - 1, 4, 5, 6 dissolved: there is no cache.
             - 7 answered: off's code is untouched. Under the probe, both arms load the wheel's neutral hook, which
               is what a prebuilt-wheel user loads.
             - 2 accepted: an option exporting `max-jobs` means serial order; a mismatch means no sandbox joins.
             - 3 accepted: bst's exact rule, with its five cases as guard rows.
             - 8 accepted: on B's path.
           Pass 1's 1, 3, 4, 5, 7 and 8 still hold as answered in v2. Attacks 2 and 6 stay dissolved.
Route:     two tracks.
           A. Nothing in bga compiles less, because the prebuilt wheel already ships `bga-token` and `jsgate.so`:
              `prebuilt.SOURCES`, and `compile_token`/`compile_jsgate` call `find` first. The head's compiles exist
              because `codspeed-probe.yml` line 114 installs `pip install -e .` (source mode). A builds and installs
              the `BGA_HOOK=prebuilt` wheel there instead. At bst's exec the capture prints one line naming each
              step before bst, its seconds, and `prebuilt`, `compiled` or `beside`. The graviton copies that line
              into each arm's builds.txt row.
           B. The show runs beside bst only when the seed is provably bst's own:
              - v = argv's `--max-jobs` if given, else `build.max-jobs` from the one config file bst reads: `-c`
                resolved against project_dir, else the first existing of
                `${XDG_CONFIG_HOME:-~/.config}/buildstream2.conf` or `buildstream.conf`.
              - seed width = v or min(affinity, 8).
              - Only then, and only when project.conf has no `(@)` include, no option with `variable: max-jobs`,
                no junction-qualified target, and there is no plan, no admission and no patch. Anything else keeps
                today's serial order.
              The show starts in its own session with no `--log-file`. Its products go to a 0700 mkdtemp outside the
              bind, then `ready.json` (carrying `max_jobs_mismatch`), then the latch's one write end closes. The shim
              reads the latch first, then merges `ready.json`. On a mismatch it records `max_jobs_mismatch` and
              joins no sandbox, so the pool, opened at the predicted seed, is never resized.
              `project_max_jobs` comes from a record without `notparallel`.
Rejected:  v2's per-user cache: foreign plants, stale keys, ENOTEMPTY and an unwritable HOME (pass 2's 1, 4, 5, 6);
           v1's `release` into an empty pool: the controller's book has no lock to move it under;
           a resize on mismatch: the same machinery; refusing to join is the shim's existing per-sandbox decision;
           the three compiles run in parallel on the path: max(0.36, 0.74, 0.43) leaves +0.34 s here;
           skipping or caching the show: as v1.
Files:     .github/workflows/codspeed-probe.yml
           tools/bst_native_build_tracer.py
           examples/11-serial-giant/graviton_arms.sh
           tests/unit/test_a_capture_prints_its_steps_before_bst.py
           tools/native_trace/bwrap_shim.py
           docs/guides/jobserver.md
           tests/unit/test_a_jobserver_arm_execs_bst_beside_its_show.py
Size:      360
Guard:     A: test_a_capture_prints_its_steps_before_bst.py, with a fake `bst`.
             - With a stamped prebuilt directory, a jobserver capture runs no `cc` and its line names token and
               gate `prebuilt`.
             - Without the directory, the line names them `compiled`.
             - The probe workflow installs a `BGA_HOOK=prebuilt` wheel.
           B: test_a_jobserver_arm_execs_bst_beside_its_show.py.
             - Pass 2's five config cases plus `--max-jobs` predict bst's value.
             - An option exporting `max-jobs`, an `(@)`, a `junction.bst:` target, or a plan each keep the exec
               after the show's exit.
             - Otherwise the exec precedes it.
             - The latch is read in both orders.
             - A show exiting 1 still writes `ready.json`.
             - A fake show that prints max-jobs 6 against a prediction of 4 gives `max_jobs_mismatch` and no join.
             - A last record with `notparallel` reads the base value.
             - A seeded walk over (shim before or after the close) x (show ok, exit 1, timeout, raise, mismatch) x
               (main-thread KeyboardInterrupt at spawn, wait, join) checks Invariant.
Mutation:  A: `compile_token` without its `find` runs `cc`, which reddens; the workflow back on `-e .` reddens.
           B: the option scan dropped execs beside on the `variable: max-jobs` row; the shim joining on a mismatch
           reddens; polling before reading hangs the after-close order; reading `buildstream.conf` when
           `buildstream2.conf` exists reddens that row.
Class:     product. The head is 2.47 s of auto's 3.42 here and 1.6 s on CodSpeed x64.
Invariant: B only; A shares no state. The pool opens with its book as today, at a seed that either equals bst's
           value or never sees a join. The latch's write end closes exactly once on every path. `ready.json` is
           written at most once, before the close. No shim opens the jobserver before EOF and `ready.json`. The
           show is killed and reaped and the thread joined before `write_decisions_with_sandbox_make`,
           `qualify_decisions` and the report.
Proof:     "is the seed bst's": bst sets the base as `build_max_jobs or cpu_count(8)` (_context.py 529), from
           argv (app.py 198) or the first existing config file. The only other writer is an option's `variable:`
           (_project.py 1109), which B refuses to predict past, and `(@)` or a junction target, which could hide
           one. After bst starts, the ready thread compares the show's value and publishes the verdict in
           `ready.json`. The shim reads it only after EOF, and nothing else writes it.
           "has the show landed": as v2. `read()` first: b'' means no writer, EAGAIN means poll then read again.
           The one write end is O_CLOEXEC, in a 0700 directory outside the bind.
Split:     A then B. A ships alone: about 60 lines, sonnet high, no systems surface but the printed line. B is the
           teardown code: opus medium by UX-1906 (dev_track_model.py reads sonnet high).
           Expected head, here: A gives off 0.55-0.60, auto 2.1-2.9 (measured above), and the gap is the show.
           A + B gives auto at off + 0.0-0.1 s: bst's first START came 0.19-0.26 s after exec with the show beside
           it, against 0.20 alone.
           On x64, derived, not measured: A cuts the compiles' ~47% share of the 1.6 s gap, leaving ~0.85 s, so it
           misses the bar; A + B should be off + <=0.1 s.
Question:  the Acceptance Test reads the probe, which A switches to the prebuilt wheel. Is that the install users
           run (real-project.md line 293 builds it), or does the owner want a source install read, where the
           compiles stay on the path? And should head end at the first sandbox rather than `START Build`
           (+0.3 s of the show's contention on 4 cores)?
```

## Required Fix

Name each step of the head with its cost, and cut the head of an `auto` arm to within 0.3 s of `off`'s.

## Out of Scope

The patch check's own cost under `--bst-patch` (`UX-2211`'s lane), if it is what remains.

## Acceptance Test

The `mixed` leg on x64 (3 repeats): `auto32`'s head within 0.3 s of `off32`'s, steps printed per arm.

## Attacks

v2's answers (the architect, 2026-12-20): 1 accepted, read-first latch; 2 dissolved, no `release`, the seed is bst's
protected max-jobs read before bst; 3 accepted, killpg and a bounded join from the main thread; 4 accepted, no `--log-
file` on the show; 5 accepted, `ready.json` on every show outcome; 6 dissolved, the compiles stay on the path from a
per-user cache; 7 accepted, joined before every reader; 8 accepted, the latch in a 0700 directory outside the bind.

Breaker design pass brk2354 on the lane F Decision (opus, 2026-12-20, main 5e09bdf53; repros in
`/tmp/claude-0/brk2354/`, uncommitted). Pass 1: 4 reproduced (2 High), 4 design attacks with no code yet, 4 tried
that hold. Real FIFOs, real `bst` 2.8.2, real `Pool`. Commands: `python3 -I /tmp/claude-0/brk2354/<script> <args>`.

### Pass 1 (UX-1904 design pass, 2026-12-20)

**new Highs: 2**

1. **High · two orders (close, then open) · design** - the shim's latch wait · a sandbox that starts after the
   ready thread closed the write end, which is every sandbox after ready · *no sandbox waits forever*. Input:
   `latch.py`: the write end opened O_RDWR|O_CLOEXEC, then closed, then the shim opens O_RDONLY|O_NONBLOCK and polls.
   Measured on 6.18: `open-then-close ([(4, 16)], b'')`, `close-then-open ([], b'')`. A reader that opens after the
   last writer left gets no POLLHUP: Linux reports HUP only if a writer came and went after the reader opened. The
   Proof's "polls for POLLHUP" never returns. Fix: read first. `b''` means EOF (ready.json then tells ready from
   dead), EAGAIN means the writer is still open, so poll POLLIN and read again. The guard runs both orders.
2. **High · identity (whose book is "the pool") · design** - `Pool.release` against `PoolController.pool` · the
   seed lands in the vault while the controller's book was fixed at construction, before the show gave
   `project_max_jobs` · *vault + held + proxies = the pool after release*. Input: `book.py <ctl_seed>`, a `Pool`
   opened with seed 0, 3 tokens deposited 0.3 s in, then stop. Measured: ctl seed None gives
   `final pool 6 vault 2 balanced False`; ctl seed 0 gives a `surplus tokens 3` row (a mint) and
   `final pool 0 vault 3 surplus 3 balanced False`; only a book of 3 known at open gives `balanced True`. No lock
   exists in controller, shutdown or lifecycle today. Fix: open the controller at pool 0. `release(n)` deposits and
   sets `controller.pool` (and its seed and `cpu_budget`) under one lock, which the tick, `_sample_vault` and
   `stop` all take, and it books only what `_put_tokens` landed. The guard holds the deposit open across an audit
   tick.
3. **Medium · a signal (TERM or INT to the tracer's pid alone) · design** - the ready thread at teardown · *an
   interrupt never hangs bst or leaves a child behind*. Input: `intr.py <daemon>`: a ready thread waits on a 5 s
   `show`, the main thread waits on bst in its own session, and `kill -INT <pid>` lands at 0.5 s. Measured:
   `main KeyboardInterrupt at 0.7`, `thread saw KeyboardInterrupt: False`. Non-daemon: the process exits at 5.06 s,
   having waited out the show (up to the show's `timeout=120`). Daemon: it exits at 0.77 s with
   `show alive after exit: yes`. The walk's KeyboardInterrupt "at each step" of the ready thread is a fault CPython
   never delivers there. Fix: the teardown sets a stop event, kills the show's and cc's process group, then joins
   the thread with a bound. Fault the main thread, not the ready one.
4. **Low · two orders (shared `--log-file`) · design** - `_bst_global_options` passes `--log-file` to the show,
   which now runs beside the build. Input: `bst --log-file L build` beside `bst --log-file L show`, against
   `--log-file L2` alone. Measured: same 49931 bytes; L loses one `START Resolving elements` and carries
   `[  [00:00:01]...SUCCESS Resolving element` spliced. Fix: drop `--log-file` from the show's argv.
5. **Medium · failed write / a mode · design** - the show exits non-zero, times out or parses no lines. Today the
   build runs on with `unknown_kind` and `kinds_read.json`. Under the Decision, EOF without ready.json refuses every
   sandbox. Input for the guard: a fake show that exits 1. Required: ready.json is still written, carrying the
   diagnostic and no kinds, and the seed is still released. Only an exception on the thread itself leaves
   ready.json absent.
6. **Medium · failed write · design** - `cc` fails for bga-token or jsgate.so after bst is running. Today that is a
   TraceError before bst starts. The Decision names no outcome. Input: `BST_TRACE_CC=false`. Required: a stated
   outcome (refuse with a named reason in the decision row, or stop bst), and no sandbox preloads a missing .so.
7. **Medium · two orders (bst exits before ready, or a cached build) · design** - the post-build readers
   (`write_decisions_with_sandbox_make`, `qualify_decisions`, the report's kinds and seed bound) read show products.
   Input: a fake `bst build` that exits 0 at once while the show sleeps 1 s. Required: join the thread before those
   readers run. `release` after `stop` deposits nothing. The final row reads pool 0, vault 0, `balanced True`.
8. **Low · identity (a sandbox process holds the latch) · design** - the latch sits in the bind, which every
   sandbox mounts read-write. A recipe that opens it O_RDWR after the close makes every later shim read EAGAIN
   forever. Fix: keep it outside the bind, in a 0700 directory like UX-2221's tickets.

Tried, holds: two bst on one project and cache (`conc_late.sh 0|3|6`, a cold cache, the show 0, 3 and 6 s after
the build started): `show rc 0 ... build rc 0 records 27` each time, no lock message, the show taking 1.5, 4.4 and
13.0 s under load. bst runs no bwrap before its first sandbox: a logging `bwrap` ahead of `/usr/bin` saw 25 calls,
all `--unshare-pid` sandboxes, the first at 3.65 s and none `--version`, so the latch gates no startup probe. A
forked child without exec that holds the write end reads `EAGAIN` (`latch.py`), but nothing in the tracer forks
without exec (`grep os.fork tools/` finds only bwrap_shim.py), so O_CLOEXEC is enough. The overlap margin:
`conc2.sh 1` x2 has the show done at 1.69 and 1.81 s and the first sandbox at 2.36 and 2.40 s.
Not tried: ENOSPC on the bind's ready.json, scale (1000 elements), off, `--plan`, admission and `--bst-patch` (no
code yet), and the real x64 margin.

### Pass 2 (UX-1904 design pass on v2, 2026-12-20)

**new Highs: 2** (the second pass with one: `UX-1905` sends the lane to the architect). Repros in
`/tmp/claude-0/brk2354/p2/` and, for the two-uid cases, `/tmp/brk2354-p2/` (uids 1001 and 65534 via `setpriv`). Real
bst 2.8.2, real `prebuilt.build`/`find`, real `read_jobserver_bst_show`.

1. **High · identity (a foreign binary) · new** - the cache lookup · *a cached binary is never a foreign one*; the
   Proof's "0700 and owner-checked". Input: uid 65534 pre-creates the cache's parent 0777; uid 1001's
   `makedirs(exist_ok=True)` accepts it; 1001 fills `key/`, checks it (`lstat` uid 1001, 0700), and between the check
   and `find`+`copy2` (forced, 3 s) 65534 renames `key/` aside and renames in its own build of a modified `hook.c`
   whose stamp names 1001's source shas (`victim.py`, `attacker.py`). Measured: `victim check: ... -> True`, then
   `victim copied .../key/hook.so planted owner of source 65534`. `find` checks a stamp against itself, not who wrote
   it. Fix: refuse the cache unless every directory from the cache root down is owned by euid (or root) and not
   group/world-writable without sticky; open the key dir `O_DIRECTORY|O_NOFOLLOW`, `fstat` it (euid, 0700), and read
   the stamp and copy each binary through that dir fd (`openat`), so no path is resolved twice.
2. **High · identity (whose max-jobs) · new** - the seed before bst · *the pool opens at bst's own width (UX-1283)*;
   the Proof's "max-jobs cannot be authored in bst 2". `_project.py` 1106 sets it, then 1109 `export_variables`
   overwrites it with any option's `variable: max-jobs` (synthetic, so element.py 3104 lets it pass); `notparallel`
   sets 1 per element (`_variables.pyx` 289). Input: `mj.sh` and `seed.py` on `proj_opt` (one enum option
   `jobs`, `variable: max-jobs`, default 2). Measured: `show 2 -> seed 1 | predicted 4 -> seed 3`; with `-o jobs 6`:
   `show 6 -> seed 5 | predicted 4 -> seed 3`; `--max-jobs 3` there: bst reads 2. v2 has no release, so the
   pool keeps 3 while every `-j2` element is `joined` to it at twice bst's width. Fix: the prediction also reads
   `options:` (project.conf, its includes, each junction's) and, when any exports `max-jobs`, keeps today's serial
   show-first order; on any show/prediction mismatch the shim refuses to join (`max_jobs_mismatch`), never "uses the
   show's" against a pool opened at the other value.
3. **Medium · capacity edge (zero) / mode · new** - the prediction rule as written. `mj.sh`, bst's own value:
   `--max-jobs 0` -> 4; conf `max-jobs: 0` -> 4; conf 2 plus `--max-jobs 0` -> 4 (not 2); `buildstream2.conf` with no
   key beside `buildstream.conf` with 2 -> 4 (bst reads only the first file that exists); `XDG_CONFIG_HOME=''` ->
   `~/.config`'s 3. Fix: `v = argv's --max-jobs if given else that one file's build.max-jobs; seed = v or
   min(affinity, 8)`; the file is `-c` resolved against bst's cwd (`project_dir`), else the first existing of
   `${XDG_CONFIG_HOME:-~/.config}/buildstream2.conf`, `buildstream.conf`. These five are the guard's rows.
4. **Medium · two orders / failed write · new** - the fill's rename. `cache_race.py`: two concurrent fills give
   `rename failed ENOTEMPTY` for the loser (and a leftover tmp dir); a truncated `hook.so` in the key dir gives
   `find ... None`, and the refill's rename `ENOTEMPTY - the key dir stays invalid`: every later capture misses
   (1.6-1.8 s back, silently) or raises. Fix: a loser discards its tmp and re-runs `find`; an existing key dir that
   fails `find` is renamed aside before the fill's rename; the printed line names `rebuilt: <reason>`.
5. **Medium · identity (a stale binary) · new** - the key. `cache_key.py`: with `CC=clang`, `find` returns the
   build stamped `gcc (Ubuntu 13.3.0...)`; with `-DBGA_FLAG_CHANGED=1 -O0` appended to `neutral_argv`, `find` still
   hits. Fix: name and check the key dir by sha256 of the sources, the four full argv lists with the compiler's
   realpath, its `--version` line, machine and libc; the reuse guard changes `CC` and one flag and expects a miss.
6. **Medium · mode (an unwritable or foreign home) · new** - the fill. `HOME=/nonexistent` and `HOME=/` as uid 1001:
   `cache mkdir: PermissionError` where today's compile into a mkdtemp reads `rc 0`. A root run with the user's
   HOME (`sudo -E`) leaves `~/.cache` root 0755 and `key/` root 0700; uid 1001 then reads `Permission denied` on
   removing `hook.so`, `key`, and on any sibling mkdir (bst's own `~/.cache/buildstream` included, when root made
   `~/.cache`). Fix: any OSError creating, filling or validating the cache compiles into the bind as today and prints
   `path (cache: <errno>)`; skip the cache when euid does not own `$HOME`.
7. **Low · mode (off) · new** - *off unchanged*. Today's off hook: `2 NEEDED [libc.so.6 ld-linux-x86-64.so.2]`,
   `LD_PRELOAD '/tmp/.bst-native-trace/hook.so'`; the cached one `prebuilt.build` makes: `0 NEEDED`, `'... hook.so
   libdl.so.2'`. And `neutral` (tracer ~3334) reads the wheel's `find("hook.so")`, not the cache's stamp. Fix: keep
   off's hook compile, or amend the invariant and set `neutral` from the copied stamp.
8. **Medium · mode · pre-existing** - `project_max_jobs` is the last record's `max-jobs`. `seed.py`: `build
   narrow-01.bst` (notparallel) -> `show 1 -> seed 0`, `build giant.bst narrow-02.bst` the same, against 4 for
   `all.bst`; the shim then reads a `-j4` element as `capped_pending` (`jobserver_decision(4, 1)`). v2's mismatch
   warning would fire on each such target. Fix: take the value from records with no `notparallel`.

Tried, holds: affinity (`taskset -c 0`: bst 1, `sched_getaffinity` 1; `vcpu/lab.py` sets it on the spawning
thread, which bst inherits); the tracer SIGKILLed mid-show (`killshow.py`): `before kill read: EAGAIN`, `after
SIGKILL read: b'' ready.json: False`, the session's show gone by +5 s. Not tried: a junction's option exporting
`max-jobs` (expected as 2), ENOSPC on `ready.json`, 1000 elements, the x64 margin.

v3's answers (the architect, 2026-12-20): pass 2's 1, 4, 5, 6 dissolved, no cache (track A installs the prebuilt wheel
in the probe); 2 accepted, an option exporting max-jobs, an include or a junction target keeps serial order and a
mismatch joins no sandbox; 3 accepted, bst's exact rule with its five rows; 7 answered, off's code untouched; 8
accepted on B's path.

## Outcome (round 235, 2026-12-20) — 🟡 partial: track A landed, track B open

**Premise:** held for A. The wheel's `compile_token`/`compile_jsgate`/`compile_hook` call `prebuilt.find` first; the
probe's `pip install -e .` was why they compiled before bst.

### The gap, measured

```text
$ python3 -I drive.py <source|wheel>   # run_traced_build, jobserver=8, a fake `bst` that exits 0, this container
source  bga head: hook compiled 0.37s, selftest before 0.05s, token compiled 1.01s, jsgate compiled 0.49s; total 1.92s
source  bga head: hook compiled 0.39s, selftest before 0.06s, token compiled 1.05s, jsgate compiled 0.56s; total 2.07s
wheel   bga head: hook prebuilt 0.00s, selftest before 0.08s, token prebuilt 0.00s, jsgate prebuilt 0.00s; total 0.08s
wheel   bga head: hook prebuilt 0.00s, selftest before 0.07s, token prebuilt 0.00s, jsgate prebuilt 0.00s; total 0.07s
```

The wheel is `BGA_HOOK=prebuilt pip wheel --no-deps .` (bga-0.8.0-py3-none-manylinux_2_33_x86_64.musllinux_1_1_x86_64.whl,
4.6 s), run under `python3 -I` from its own install. The show is not in this table (the fake bst has none); the
architect's v3 reading above puts it at 1.45-2.26 s, B's.

### After

```text
$ python3 -m pytest -n 2 -q tests/unit/test_a_capture_prints_its_steps_before_bst.py
7 passed
```

One line at bst's exec, to stderr, so `graviton_arms.sh`'s `2>&1 | stamp` log carries it: `bga head: <step> <prebuilt|
compiled|before> <s>s, ...; total <s>s`. `before` is a step run serially ahead of bst (`show`, `selftest`); B's `beside`
is not built. `build()` copies the line after the row's `giant-peak` field; `owner_reading.py` and `patched_arms.py`
match the row by prefix. The x64 acceptance (`auto32` head within 0.3 s of `off32`) is not read: it needs B and a run.
`dev_sizes.py --check` holds: the four `compile_*` bodies became one `_stage`, 12931 -> 12929 lines; `tests/quality_baseline.json`
drops four S603 entries and adds one (`--force --reason UX-2354`: `_stage`'s one `subprocess.run`).

### Mutations verified red and reverted (7)

| mutation | red | count |
|---|---|---|
| `compile_token` without its `find` | stamped directory runs `cc` | 1 failed, 6 passed |
| the workflow back on `pip install -e .` | the probe installs the prebuilt wheel | 1 failed, 6 passed |
| `head_printed()` dropped from the exec | the line, in both modes, and once | 3 failed, 4 passed |
| the row without `${steps}` | the arms script copies the line | 1 failed, 6 passed |
| every step labelled `compiled` | the stamped directory's line | 1 failed, 6 passed |
| the show's `_HEAD.append` deleted | the show is a step | 1 failed, 6 passed |
| the self-test's `_HEAD.append` deleted | the self-test is a step | 1 failed, 6 passed |

### Deviation

Left for the orchestrator.
