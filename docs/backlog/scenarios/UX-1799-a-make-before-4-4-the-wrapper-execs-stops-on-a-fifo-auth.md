# UX-1799: a make before 4.4 the wrapper execs past the relay stops on a `fifo:` auth

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-1862 | **Found by:** UX-1862's verifier, round 206, 2026-12-06 | **Serves:** R5, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py

## Motivation

`UX-1862` hands a make 4.4 element `fifo:PATH`. A make before 4.4 that inherits it stops with `internal error:
invalid --jobserver-auth string`: a 4.3 on PATH under a 4.4.1 recipe, and lto-wrapper's own `make` under `-flto=auto`.
The relay already hands such a make a pair; every path the wrapper execs make on directly (no -j, a bare -j, -j1,
`SUBPOOL=off`, `widen`, no helper) passed `fifo:` through.

## Decomposition

surfaces: `bga_run_make` in the wrappers' `_common.sh`
guards: makes 4.2.1, 4.3, 4.4.1; each exec path; MAKEFLAGS with and without `--`
track: judgement — the choice made per exec'd make at run time, not from the PATH make

## Required Fix

The make wrapper hands a make >= 4.4 `fifo:PATH` and an older make the same FIFO as an fd pair, on every path.

## Out of Scope

A make exec'd by absolute path, which skips the wrapper: `UX-1856` (jsgate's constructor). A static make.

## Acceptance Test

`python3 -m pytest tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py`: each make finishes, runs
every job inside a pool of 4 and returns the vault's 3 tokens; a 4.4.1 recipe still reads `fifo:`.

## Outcome

Round 206, 2026-12-06.

**Gap.** The guard on the tree before the fix (mutation M1 below is that tree's wrapper): `12 failed, 13 passed`,
every 4.2.1 and host (4.3) cell but `-j1`. lto-wrapper on a 3-token FIFO, objects from six `-flto` units,
`gcc -O2 -flto=auto -flto-partition=max`, `MAKEFLAGS=" -j4 --jobserver-auth=fifo:v"`, gcc 13.3, host make 4.3:

```text
arm                      rc  stderr
PATH make 4.3            1   make: *** internal error: invalid --jobserver-auth string 'fifo:/tmp/.../v'.  Stop.
wrappers, then make 4.3  0   -
```

**Close.** `bga_fifo_pair` runs just before each exec of make past the relay, never before the relay, which hands
an older make its own pair. When MAKEFLAGS holds a `fifo:` word and the real make's `--help` has no
`jobserver-style`, the last `fifo:` auth is opened read-write (never blocks) on the highest fd of 9..3 the caller
has free. Every auth word before ` -- ` becomes that one pair. Only the switches are re-split; the variables after
` -- ` pass through byte for byte. If the last auth is a pair, only the `fifo:` words go. `-j1` reads no auth and
is left alone. If there is no FIFO or no free fd, MAKEFLAGS is left untouched, so make stops loudly rather than run
outside the pool. The guard: `62 passed` (25 make cells, the relay path among them, and 32 unit cells under sh and
bash). The no-helper `-j1` serial fallback is gone (`test_a_fallback_that_cannot_relay_keeps_make_inside_the_pool.py`:
27 passed). Cost: one `make --help` per wrapped make under a fifo auth, measured by the verifier over 100 runs at
1.5-2.5 ms against 11-13 ms for a wrapped no-op make.

**Verifier holds, answered** (opus, round 206): fd 9 was taken over from a caller that held it, and a `9>lock`
recipe then wrote into the FIFO (peak 8); the relay path leaked the vault fd to plain recipe lines; tab and newline
inside variable values were re-split; `fifo:` followed by a pair still stopped 4.2.1; and the new test's skip reason
was undeclared. Each now has a cell.

**The two caveats.** UX-913's GCC-driver shim (`BST_TRACE_FLTO_ACTIVE=1`) strips the auth before lto-wrapper, so
nothing reaches the make it runs. The link succeeds with rc 0 under the shim alone, and with the shim ahead of the
make wrapper. A top make named on the command line resolves to the wrapper on PATH. A top make run by absolute path
reads the shim's `UX-1862` choice instead. That is right when the binary is the PATH make's version; otherwise it is
`UX-1856`'s residual.

| mutation | red of 62 |
|---|---|
| no pair on exec (the gap) | 12 |
| fd 9 whatever the caller holds | 4 |
| no `set -f` / `set +f` always | 2 / 14 |
| the pair's other auth words kept | 4 |
| no `-p` check | 4 |
| variables re-split | 18 |
| `-j1` translated | 4 |
| the pair before the relay | 4 |
| 4.4.1 translated too | 6 |

**Deviation:** none. A make that cannot open the FIFO still stops with rc 2, as before.

Codex on #398 (r4817247526): a `--` between tabs (`... --\tV=x`) was not seen as the end of the switches, so the
pair landed after it and make 4.3 read it as a variable. The split now takes any blank around `--`; the tab and
newline rows (unit, and the end-to-end `tab vars` tail) red 14 of 85 with it undone.
Then r4817320759: a tab before the auth word skipped the pair (make 4.3: rc 2, `invalid --jobserver-auth string`).
The FIFO check now reads the switches after that split, any blank before the word; the `tab auth` rows red 10 of 104
with the space-only check back.
