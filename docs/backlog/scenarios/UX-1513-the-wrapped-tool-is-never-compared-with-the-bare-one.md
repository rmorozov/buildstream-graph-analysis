# UX-1513: a wrapped tool is never compared with the bare one, so each linker grammar needs its own test

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_wrapped_tool_matches_the_bare_one.py`

## Motivation

16 of the 73 defects were argv grammar: gold's boolean `--threads`, lld's last-wins rule
through `@rsp`, `-t`, `-flavor` at argv[1], COFF `/threads:`, ThinLTO's own count, `--`.
Three are still open on #361 (`ninja -- -t`, `ninja -C -j8`, `-plugin-opt=jobs=8` inside a
gold `@rsp`). Each landed with a test for its one shape; Ruslan's finding on `-C -j8` asked
for a bare/wrapped comparison.

## Decomposition

surfaces: a new guard over `tools/native_trace/wrappers/`; the pinned clients from `tools/compat_clients.py`
guards: exit status, outputs and peak threads, bare against wrapped
gap: a generator of argv shapes per tool (options taking a value, `--`, `@rsp`, flavors)
track: bounded

## Required Fix

One parity guard: for each wrapped tool and a generated set of argv shapes, run the bare
tool and the wrapped one under `make -jN` and compare exit status, output files and peak
threads (wrapped peak at or under N; bare and wrapped otherwise equal).

## Out of Scope

New wrappers.

## Acceptance Test

The three open #361 shapes are cases and pass. Mutations: let the wrapper treat `-C`'s
value as a width (red), drop the `--` boundary (red).

## Decision

Architect, 2026-12-02. Premise correction: the three #361 shapes the Motivation calls open are fixed and guarded - ninja `-C -j8` and `-- -t` bare against wrapped in `tests/unit/test_a_wrapped_ninja_reads_its_argv_as_ninja_does.py` (UX-1487), gold `@rsp` `-plugin-opt=jobs=` at `tests/unit/test_a_linkers_width_is_its_last_word.py:151-172`. The row stands as the generic guard that retires per-grammar tests.

```text
Route:     one seeded parity guard: a per-tool argv grammar table (options taking a value, `--`, nested @rsp,
           flavor at argv[1], width flags before/after) yields 8 shapes per tool per seed; each runs bare and
           wrapped under make 4.4 -j4 through jobserver_peak's width-logging shim before the real pinned tool
           (ninja 1.13, lld 22, gold); compare exit status, output sha256, summed width (wrapped <= 4)
Rejected:  hypothesis-driven shapes (real tools ~1 s a run blow the tier; a seed replays); an argv-text oracle
           (compares the wrapper with itself); per-grammar tests (the status quo this retires)
Files:     tests/wrapper_argv_shapes.py (new); tests/unit/test_a_wrapped_tool_matches_the_bare_one.py (new);
           tests/unit/test_a_wrapped_ninja_reads_its_argv_as_ninja_does.py (its CASES become pinned shapes); tests/tiers.py
Guard:     tests/unit/test_a_wrapped_tool_matches_the_bare_one.py - per (tool, shape): same exit, same bytes, peak <= N
Mutation:  drop C from bga_ninja_scan's `[dfjklwC]`; delete `--) break`; drop bga_rsp's `--` inlining
Class:     product (R4)
Invariant: none
```

Estimate ~200 test lines, opus.

Session, 2026-12-02: the grammar table carries the make wrapper's argv forms too - `-j 8`, `-j8`, `--jobs=8`,
`--jobs 8`, `-kj8`, `-C d -j8`, bare `-j`, `-j1`, a MAKEFLAGS holding `-- VAR=x`; extra mutation: make reads
`-C`'s value as a width.

## Outcome (round 184, 2026-12-02) — 🟢 Done

**Premise:** held in part — the three #361 shapes were guarded (the Decision); no guard ran make, or any tool
under a pool, bare against wrapped. The new guard's first run found a wrapper defect no guard held; fixed here.

### The gap, measured

`tests/unit/test_a_wrapped_tool_matches_the_bare_one.py` on 1f7ff9db5 (pool 4 then):

```text
$ python3 -m pytest -n 1 -q tests/unit/test_a_wrapped_tool_matches_the_bare_one.py tests/unit/test_a_wrapped_ninja_reads_its_argv_as_ninja_does.py
FAILED ...[ninja:seed7:-vC -j8 -j 8 -d keeprsp -- -j9]   E   assert 6 <= 4
1 failed, 71 passed in 79.68s
$ MAKEFLAGS="-j4 --jobserver-auth=fifo:$PWD/f -- VAR=x\ --jobserver-auth=fifo:/gone" ninja-1.13 -v
ninja: error: Could not initialize jobserver: Error opening fifo for reading: No such file or directory
```

ninja 1.13 takes MAKEFLAGS' last auth, one inside a command-line variable past `--` too, fails to open it and
runs at its own default width (`--help`: 6 on 4 cores); the wrapper's fifo client path passed MAKEFLAGS on as is.

### The close, measured

Fix (`_common.sh`, ninja's 1.13 client path only): when MAKEFLAGS holds a `--`, ` --jobserver-auth=<trusted>`
is appended, so ninja's last auth is the pool's; make reads that word as a variable, never an auth, and its
own path (UX-1543) is untouched. By hand, the appended MAKEFLAGS: `Jobserver mode detected`, `[1/6]`, no error.

`tests/wrapper_argv_shapes.py`: a grammar table per tool (ld.lld, generic `lld -flavor gnu`, ld.gold with GCC's
LTO plugin, ninja 1.13, make 4.4.1) and `shapes(tool, seed)`: 8 per tool per seed, options with values, widths
before and after, `--`, a run of words in an @file (nested at 0.4), the top make's `VAR=` (MAKEFLAGS' `-- ...`)
and the auth style. Pinned: the ninja file's 6 CASES (moved here, that file imports them), `-j8 -- -j9`,
`-j8 all` under `VAR='x --jobserver-auth=fifo:/gone'`, gold's `@rsp` with `-plugin-opt=jobs=8` and with `--`
after a width, and the 11 make forms. Each runs bare and wrapped under pinned make 4.4.1 `-j2`; a linker's
width is a shim's log before the real one. The pool is 2 so ninja's default (asserted above it, from its own
`--help`) shows when a client falls back: with the pool at 6, that assertion fails `assert 6 > 6`.

```text
$ python3 -m pytest -n 1 -q <both files>
73 passed in 112.95s
bare, seed 1513 at pool 4: 34 of 60 shapes peak above 4 (24 at most); 7 exit non-zero (lld refusing `--`, -k)
```

### Mutations verified red and reverted (6)

| # | mutation (`tools/native_trace/wrappers/_common.sh`) | reddened |
|---|---|---|
| A1 | drop `C` from `bga_ninja_scan`'s `[dfjklwC]` | 5 of 16 ninja (`-C -j8 all`, `-vC -j8 all`, 3 seeded) |
| A2 | delete `bga_ninja_scan`'s `--) break` | 2 of 16 ninja (`-j8 -- -j9`, seed7) |
| A3 | `bga_refs`: `if [ "$bga_ddk" != 0 ]` -> `if false` (no `--` inlining) | 3 of 10 gold (`@w.rsp`) |
| A4 | make reads `-C`'s value as a width: `[CfIoWE]` -> `[fIoWE]` | 4 of 19 make (`-C -j8 all`, 3 seeded) |
| A5 | delete `bga_run_make`'s auth-loop `--) break` | 3 of 19 make (`-j8 all` with `VAR='x --jobserver-auth=...'`) |
| A6 | drop the append (its `case` line -> `:`) | 2 of 16 ninja (`-j8 all` pinned, seed7: `6 at once under make -j2`) |

A5 first passed 19/19: `VAR=--jobserver-auth=...` is one word, `VAR=...`, that no loop reads as an auth; the
value now holds a space, so MAKEFLAGS' `VAR=x\ --jobserver-auth=...` splits. A6 first deleted the line and left
an empty `if` body: 16 of 16 red on a syntax error, not the guard; rerun as a no-op.

### Deviation from the Required Fix

A wrapper fix inside a guard row (the session's call); ninja's `--jobs=8` and a dangling `-j` are not
generated, as the wrapper repairs both on purpose (UX-888); `bad` is a goal only beside `-k`.

```text
$ make lint
rc=0
```
