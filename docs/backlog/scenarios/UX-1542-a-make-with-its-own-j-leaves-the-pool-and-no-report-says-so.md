# UX-1542: a make with its own -j leaves the pool and no report says so

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-843` | **Found by:** Ruslan's field reports, 2026-12-02 (the round-183 thread) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py`

## Motivation

`UX-843` scrubs the `-jN` BuildStream composes (`MAKEFLAGS`, `JOBS`), but a build command that spells its own width
(`sh -c -e "make -j8"`, `$(MAKE) -j8` in a recipe, `MAKEFLAGS += -j8` in a Makefile) is inside the script, where
`bwrap_shim` never looks. make then finds our `--jobserver-auth` and its own `-j8`, prints
`warning: -j8 forced in submake: resetting jobserver mode`, drops the auth and runs a private pool of 8 while the
sandbox holds one pool token. Ruslan has seen it in field reports. Today nothing says so: no file under `tools/`,
`bga/` or `tests/` matches `resetting`, and `docs/design/continuous-build-improvement.md` lists recursive make as
unexamined.

## Decomposition

surfaces: `tools/native_trace/hook.c` START line; the Plane 2 reader in `tools/bst_native_build_tracer.py`; a finding
in `bga/findings.py`; the jobserver summary in the report
guards: a capture of an element whose script runs `make -j8` names the element, the make, its width and the pool it
left
gap: a build command or Makefile that sets its own width under an injected auth
track: judgement (the signal is a decision: argv or auth)

## Required Fix

Read the escape from the auth, not from argv: argv misses `MAKEFLAGS += -jN` and any tool that starts its own pool.
The hook's START line gains one field, the `--jobserver-auth` its process inherited in `MAKEFLAGS` (absent when
none, no other environment). A process whose auth differs from its sandbox's injected one, or a make whose `cmd=`
carries `-jN` (N > 1) beside an inherited auth, is a **pool escape**. The report names, per element: the escaping
process, its width (`-jN` when argv has it, else "unknown"), its parent, and the descendants that ran under the
foreign auth with their CPU seconds. `bga analyze` emits one finding per element.

Measure the warning's wording on both pinned makes (4.2.1, 4.4.1) and record it; the finding does not read stderr.

## Out of Scope

Keeping the make in the pool (`UX-1543`); ninja's own `-j` (its wrapper already caps, `UX-1480..1487`).

## Acceptance Test

An example element whose build command is `sh -c -e "make -j8"` and one whose Makefile says `MAKEFLAGS += -j4`,
captured under `--jobserver auto`: the report names both elements as pool escapes with widths 8 and unknown; a plain
`make` element is not named. Mutations: compare argv only (the Makefile case goes unreported, red); drop the auth
field from the START line (red).

## Outcome (round 184, 2026-12-02) — 🟢 Done

**Premise:** held — under an injected auth a make with its own width runs a private pool, and nothing said so.

### The gap, measured

```text
$ git show 72a6d6d18:tools/native_trace/hook.c | grep -c jsauth   -> 0 (no reader of the auth a process held)
# sh -c "<make> <argv>", MAKEFLAGS=" -j2 --jobserver-auth=R,W", one pipe, one token; the warning, and a recipe's MAKEFLAGS
4.4.1 -j8     -j8 forced in submake: resetting jobserver mode.    child: -j8 --jobserver-auth=fifo:/tmp/GMfifo4822
4.4.1 +=-j4   -j4 forced in makefile: resetting jobserver mode.   child: -j4 --jobserver-auth=fifo:/tmp/GMfifo4829
4.3   -j8     -j8 forced in submake: resetting jobserver mode.    child: -j8 --jobserver-auth=5,6 (injected 3,4)
4.3   +=-j4   -j4 forced in makefile: resetting jobserver mode.   child: -j4 --jobserver-auth=3,4, a new pipe, fds closed
4.2.1 -j8     -jN forced in submake: disabling jobserver mode.    child: -j8 --jobserver-auth=5,6
4.2.1 +=-j4   (none)                                              child: -j4 --jobserver-auth=3,4, the same pool
-j (all 3)    -j0 forced in submake: resetting (4.2.1: -jN ... disabling)   child: -j, no auth at all
$ T='import os,subprocess,sys,time; r,w=os.pipe(); env={k:v for k,v in os.environ.items() if k!="MAKELEVEL"}; \
  env["MAKEFLAGS"]=f" -j2 --jobserver-auth={r},{w}"; t=time.monotonic(); \
  subprocess.run(["sh","-c",sys.argv[1]],env=env,pass_fds=(r,w),capture_output=True); print(round(time.monotonic()-t,2))'
$ python3 -c "$T" "<make> -f Makefile.t"   # MAKEFLAGS += -j4 over four `sleep 1`; Makefile.s the same, plain
GNU Make 4.4.1: mf+=-j4 1.01s  -j 1.01s  plain 4.01s
GNU Make 4.2.1: mf+=-j4 4.01s  -j 1.01s  plain 4.01s
GNU Make 4.3:   mf+=-j4 1.01s  -j 1.01s  plain 4.01s
```

Every make leaves the pool on `-jN` and on a bare `-j`; 4.4.1 and 4.3 also on a Makefile's `+= -j4`, 4.2.1 does not.
4.3's re-minted pipe reused the injected `3,4`, so a two-fd injection can read the same word: the shim's `N,N`
cannot. 4.2.1 is nix_store_fetch's `make-4.2` pin, which the guard stages as a compat client on first use.

### After

```text
$ python3 -m pytest -p no:xdist -q tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py
7 passed in 1.66s
# 4.4.1, fd: argv.bst 8 | makefile.bst None | unlimited.bst unlimited; plain, -j1, 9,9 re-export, stale first
# word, no injected auth, one element twice without inv: none named. One row (dbg capture):
argv.bst 8 desc 4 cpu_us 4766 wall_us 5555 used 8 argv useful 0.86 bound_us 0
$ python3 -c "...read_jobserver_escapes(big.log) ... stream_trace_events(big.log)"   # 100k START/END pairs, jsauth
read_jobserver_escapes 0.82s  stream_trace_events 0.62s   (0.80/0.52, 0.85/0.60 on two reruns)
$ dev_touching.py --base 72a6d6d18 | pytest -n 1   # at db5fae12e
2 failed, 6796 passed: test_every_skip_reason_is_declared (an undeclared skip) and
test_ci_builds_a_generated_project::...declared_pair (the unreachable set); both fixed before db5fae12e
$ dev_touching.py --base 27f9b160b | pytest -n 1   # these fixes
6224 passed, 108 skipped in 551.11s
```

The selector missed the context map and the member count: `pool_escapes.py` was untracked when it ran. The bst
arm (`escapes.bst`, CI's `Capture 10-jobserver's pool escapes (UX-1542)`) first runs in CI: no bst here.

### Mutations verified red and reverted (13; `mutate.py`, each from a copy)

| # | mutation | reddened (of 7) |
|---|---|---|
| A1 | argv only (`_foreign` False) | 5: both 4.4.1, 4.2.1, finding, foreign-word |
| A2 | hook drops `jsauth` | 4: both 4.4.1, 4.2.1, finding |
| M3 | words only (no `dev:ino`) | 4: the `9,9` re-export is named |
| M5 | no argv branch | 4: bare `-j` hands its children no auth |
| M6 | no `ld.so --argv0` strip | 4 |
| M7 | width `>= 1` | 4: `-j1` named |
| M8 | no fstat of an fd pair | 4: the re-export is named |
| M9 | `dev:ino` only | 2: 4.2.1's `5,6` children, foreign-word |
| M10 | first auth word | 4: the stale first word |
| M11 | one root per sandbox | 4: an element run twice without inv |
| M12 | first authed process is the root | 4: no injected auth, two `make -j4` |
| G1 | bound over the width used | 1: the gain arithmetic |
| G2 | any unended pid is an exec | 1: a reused pid |

### Deviation from the Required Fix

One `pool-escape` finding, a detail line per element: ids are unique per document. Descendants are the escape's
subtree, its 20 heaviest by name with CPU seconds, the rest a count and a total. The gain bound is
`(useful - used) / useful * wall`, useful = subtree CPU over the escape's lifetime (a lower bound: no dependency
graph), used = argv's N else the observed peak of its jobs; idle tokens are unknown because the ledger carries
only the run's `idle_token_s`, no series. Known limit: a SIGKILLed process whose pid a sibling under the same
parent reuses reads as an exec.

**Breaker, round 184.** With no argv N, `width_used` is the most jobs at once - a make's children, each to its
subtree's last END - not the leaves, which read 4 at a peak of 14 for `MAKEFLAGS += -j16` under a `-j2` relay (leaves:
1 failed; own END: 1 failed). That escape stands: make mints it past the relay's reach. The escape reader streams the
ledger it listed (1,037 MB RSS at 1M rows): flat peak, 10k to 50k rows (listed: 1 failed).
