# UX-1849: a -j1 beside a MAKEFLAGS append is no pin

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker pass 3 on 1c80b198 (brk-c15 P1, /mnt/project-files/steward-breaker-2026-12-04/brk-c15/pass3/REPORT.md) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_make_read_as_j1_runs_one_job.py`

## Motivation

`make -j1 'MAKEFLAGS+=-k'` under a pool of 4 runs 64 of 64 targets at once (5/5, make 4.4.1 and 4.3, dash and bash; on
main too). The wrapper execs a `-j1` untouched. make resets on `-j1`, and its `+=` then re-reads the inherited auth as
`--jobserver-auth=-2,-2`, which sets no limit. A serial pin needs a relay of width 1, and `bga-token relay` refuses
`N < 2`.

**With the gate, 2026-12-25** (main `698d477bb`): it does not help, so this stays High. The cell is `_wrapped`'s of
`test_a_make_that_mints_its_own_pool_is_fed_from_ours.py`, 24 jobs of 0.4 s under a FIFO pool of 4, one run each. Peak jobs:

```text
argv                              make    no pool   relay     gated
-j1 MAKEFLAGS+=-k                 4.2.1   1         1         1
-j1 MAKEFLAGS+=-k                 4.3     1         24        24
-j1 MAKEFLAGS+=-k                 4.4.1   1         24        24
-j1 GNUMAKEFLAGS+=-k              all     1         1         1
GNUMAKEFLAGS=-j1 GNUMAKEFLAGS+=-k 4.2.1   1         4         4
GNUMAKEFLAGS=-j1 GNUMAKEFLAGS+=-k 4.3+    1         1         1
MAKEFLAGS=-j1 MAKEFLAGS+=-k       4.2.1   1         exit 2    4
MAKEFLAGS=-j1 MAKEFLAGS+=-k       4.3     1         exit 2    1
MAKEFLAGS=-j1 MAKEFLAGS+=-k       4.4.1   1         1         1
```

Each exit 2 is a make before 4.4 refusing the pool's `fifo:` auth ("invalid --jobserver-auth string").

## Decomposition

surfaces: `bga_run_make` (`_common.sh`), `relay_main` (`token.c`: width 1 as a pipe of no slots, never borrowing)
guards: `-j1`, `MAKEFLAGS=-j1`, `GNUMAKEFLAGS=-j1` beside `MAKEFLAGS+=`/`GNUMAKEFLAGS+=`, on 4.2.1/4.3/4.4.1
gap: the pin holds only while make keeps no `+=` that re-reads the auth
track: judgement — relay at 1, or a rewrite that keeps make serial without a reset

## Decision

```text
Route:     A make the wrapper reads as -j1 is handed no auth: each unescaped auth word of MAKEFLAGS becomes `-j1`, every other byte
           stays. With no word to read again its `+=` sets no width, and a make before 4.4 meets no `fifo:`. BGA_PIN_AUTH names
           the pool to a wrapped make below that sets a width of its own (argv, or MAKEFLAGS' last -jN), which then joins it as
           any make with that auth does; a wrapped ninja or linker below is serial. In every policy; `off` names no pool.
Rejected:  `relay 1`, a pool of no slots: make resets on -j1 and would still read the relay's word again as "-2,-2, no limit".
           Dropping the `+=`: it carries the caller's own flags. The first form here, which dropped every -j from MAKEFLAGS and its
           assignments by splitting on blanks: attacks 1 and 2.
Files:     tools/jobserver/client/wrappers/_common.sh, tools/jobserver_preflight.py (the hazard goes), docs/guides/jobserver.md
Guard:     tests/unit/test_a_make_read_as_j1_runs_one_job.py: each -j1 spelling on 4.2.1, 4.3 and 4.4.1, wrapped and gated: one job, rc 0
Mutation:  the `1:1` branch skipped; the auth kept; the branch under `off` skipped; the join removed; the escape unread; a width misread
Class:     product
Invariant: A make read as -j1 runs one job at a time on the slot its caller holds, and its flags reach it as written but for the
           auth. A wrapped make below it is as serial, or with a width of its own runs inside the pool.
Proof:     p1849/run.py: 20 cells on three makes, 24 jobs under a pool of 4, before and after; the vault's bytes counted after each;
           the breaker's sub.py and flags.py: 23 makes below a pin and 26 MAKEFLAGS values, the base beside the change.
```

## Attacks

The breaker's first pass, on the first form (`b63cd1bf3`), makes 4.2.1, 4.3 and 4.4.1, a FIFO pool of 4. "Now" is the form above.

| # | input | base | first form | now |
|---|---|---|---|---|
| 1 High | `-j1 MAKEFLAGS+=-k`, recipe `$(MAKE) -j16`, 24 jobs | 4 | 16, a pool of its own | 4 |
| 2 High | `--eval=X=ninja\ -j3` in MAKEFLAGS, `make -j1` | `ninja -j3` | `ninja\`, rc 0 | `ninja -j3` |
| 3 pre-existing | plain `-j1`, recipe `$(MAKE) -j16` | 16 | 16 | 4 |
| 4 Low | the auth is a pair, `MAKEFLAGS=-j1`: the pool's fd is open in a recipe | closed | open | open, as below argv `-j1`: a make below joins by it |
| 5 Low | `-j1` beside 40,000 assignments, bash | 1.13 s | 7.84 s | 1.14 s |

The second pass, on the reworked form (`77dfd53e1`): no High, and the pin held on every make. `now` is the closed code.

| # | input | base | second form | now |
|---|---|---|---|---|
| 6 Medium | below the pin, `MAKEFLAGS='-j 1' make`, or a value holding a newline and `-j8`: serial in make | 1 | 4 | 1 |
| 7 Medium | 120 KB of plain words before the auth, `make -j1`, dash / bash | 0.01 s / 0.02 s | 6.13 s / 13.35 s | 0.03 s / 0.10 s |
| 8 Low | below the pin, `MAKEFLAGS=kj8 make`, `--jobs=8` | 8 | 8 | 4 |
| 9 Medium, the verifier's | below the pin, `MAKEFLAGS=' nj4' make`: the auth stood before the letters | dry run | rc 2, `No rule to make target 'nj4'` | dry run |

The five Lows left are in the round document. A width a Makefile sets below the pin still mints a pool (`UX-3662`), and a relayed make still splits such a value (`UX-3661`): both on the base.

## Required Fix

A make the wrapper reads as `-j1` runs at most one job, whatever it appends to MAKEFLAGS.

## Out of Scope

A make with no wrapper in front of it.

## Acceptance Test

`-j1 MAKEFLAGS+=-k` with 64 targets under a pool of 4 on each make: peak 1. Mutation: the fix undone (red).

## Outcome

**The gap and the close**, `p1849/run.py`, 24 jobs under a FIFO pool of 4, through the wrapper; the gated cells read the same:

```text
argv                          make         before      after
-j1 MAKEFLAGS+=-k             4.4.1, 4.3   24 of 24    1
-j1 MAKEFLAGS+=-j8            4.4.1, 4.3   24 of 24    1
MAKEFLAGS=-j1 [MAKEFLAGS+=-k] 4.3, 4.2.1   rc 2        1
MAKEFLAGS+=-j1                4.3, 4.2.1   rc 2        1
the others                    each         1           1
```

rc 0 and the vault's 3 bytes back in every cell. The rc 2 was not in this row: `invalid --jobserver-auth string 'fifo:...'`.

```text
$ python3 -m pytest -q -n 4 tests/unit/test_a_make_read_as_j1_runs_one_job.py
95 passed
```

**Mutations**

| mutation | red |
|---|---|
| the `-j1` branch skipped | 70 failed |
| the auth kept | 18 failed |
| the branch skipped under `off` | 1 failed |
| the auth word dropped, no `-j1` in its place | 7 failed |
| a make below the pin does not take the pool back | 11 failed |
| an escaped blank read as a split, in the drop / in the width | 3 failed / 1 failed |
| a pair of backslashes read as one escape | 1 failed |
| in the width: a newline splits / ` -- ` unread / the first word's bundle unread | 1 failed each |
| each cut re-reads its head | 1 failed |
| the auth in front of the letters / a leading blank kept | 1 failed each |
| a pool that is gone named / a pool named under `off` / any first word dropped as an auth | 1 failed each |
| in the width: `--old-file`'s value / `-j8 -j0` / `-j-1` | 1 failed each |
| the serial test reads the first `-j`, not the last / does not read `BGA_PIN_AUTH` | 3 failed each |

**What changes for a user:** make's own `-j1 forced in submake: resetting jobserver mode` is gone, since no pool is handed to it; the doctor's
`jobserver-j1-append` hazard is retired; `$(MAKE) -jN` below a `-j1` make now runs inside the pool.

**Not read as `-j1`, so inside the pool, not one job:** `GNUMAKEFLAGS=-j1` in the environment; `-j1` in the inherited MAKEFLAGS beside an auth; on
4.2.1, `GNUMAKEFLAGS=-j1` on argv and a Makefile's own `MAKEFLAGS += -j1`. None passes the pool.
