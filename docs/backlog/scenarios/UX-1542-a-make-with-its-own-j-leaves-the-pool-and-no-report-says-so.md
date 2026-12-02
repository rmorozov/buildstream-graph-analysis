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

**Premise:** held — under an injected auth a make with its own `-jN` runs a private pool, and nothing said so.

### The gap, measured

```text
$ git show 72a6d6d18:tools/native_trace/hook.c | grep -c jsauth          -> 0
$ git grep -n resetting 72a6d6d18 -- tools bga tests                       -> 2 hits, neither about make
# measure.py: sh -c -e "<make> ...", MAKEFLAGS=" -j2 --jobserver-auth=<R,W | fifo:P>", one token
make 4.4.1 -j8         make: warning: -j8 forced in submake: resetting jobserver mode.   child: -j8 --jobserver-auth=fifo:/tmp/GMfifo4822
make 4.4.1 +=-j4       make: warning: -j4 forced in makefile: resetting jobserver mode.  child: -j4 --jobserver-auth=fifo:/tmp/GMfifo4829
make 4.2.1 -j8 (fd)    make42: warning: -jN forced in submake: disabling jobserver mode. child: -j8 --jobserver-auth=5,6 (injected 3,4)
make 4.2.1 +=-j4 (fd)  (no warning)                                                     child: -j4 --jobserver-auth=3,4, fds closed
# timing.py: four 1 s jobs, MAKEFLAGS += -j4, one-token pool
make 4.4.1: 1.01 s (left the pool)          make 4.2.1: 4.01 s (stayed in it)
```

4.4.1 leaves the pool both ways; 4.2.1 leaves it on argv only. make 4.2.1 is the nix_store_fetch `make-4.2` pin,
which the guard stages as a compat client on first use (a fresh `BGA_COMPAT_DIR`: 4 passed, both shims staged). A plain 4.4.1 recipe child under fd auth sees `-2,-2`
(fds closed), which is no pool, not a foreign one.

### After

```text
$ python3 -m pytest -p no:xdist -q tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py
....                                                                     [100%]
4 passed in 1.29s
# the same capture (4.4.1, fd), read_jobserver_escapes:
argv.bst 8 .../make -j8 | parent: sh -c -e .../make -j8 | auth 3,3 ['fifo:/tmp/GMfifo30290'] 4 6462
makefile.bst None .../make | parent: sh -c -e .../make | auth 3,3 ['fifo:/tmp/GMfifo30296'] 4 6038
# finding: "2 elements left the jobserver pool for a make of their own — escape-argv.bst at width 8"
# second pass, 100k processes all carrying jsauth: 1.41 s, against 1.13 s for stream_trace_events alone
```

```text
$ python3 tools/dev_touching.py --base 72a6d6d18 --list | xargs python3 -m pytest -n 1 -q
2 failed, 6796 passed, 108 skipped in 662.97s   # a skip reason, the census's declared set: both fixed, 32 passed
```

The START line carries `jsauth=<word>[@<ino>]`; `pool_escapes.py` names the argv make at width 8 and the Makefile
make at unknown, on fd and fifo auth; plain `make` is not named; 4.2.1 names only argv. `escapes.bst` in
examples/10-jobserver and CI's `Capture 10-jobserver's pool escapes (UX-1542)` step carry the bst capture: no bst
here, so that arm first runs in CI.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | classify from argv only (`foreign()` returns False) | both 4.4.1 cases and the finding: 3 failed, 1 passed (4.2.1 is argv-only) |
| A2 | drop the field (`hook.c` writes `""` for `g_jsauth`) | all four: 4 failed |

### Deviation from the Required Fix

One `pool-escape` finding with one detail line per element, not one finding per element: ids are unique per
document (`test_a_finding_says_whether_it_is_new_since_the_baseline.py:124`). Foreign is the inode when both
resolve, else the word: `bga_run_isolated` re-exports the same pipe as `9,9`, which word-or-inode would name.

