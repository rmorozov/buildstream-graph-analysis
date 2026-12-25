# UX-1849: a -j1 beside a MAKEFLAGS append is no pin

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker pass 3 on 1c80b198 (brk-c15 P1, /mnt/project-files/steward-breaker-2026-12-04/brk-c15/pass3/REPORT.md) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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

## Required Fix

A make the wrapper reads as `-j1` runs at most one job, whatever it appends to MAKEFLAGS.

## Out of Scope

A make with no wrapper in front of it.

## Acceptance Test

`-j1 MAKEFLAGS+=-k` with 64 targets under a pool of 4 on each make: peak 1. Mutation: the fix undone (red).
