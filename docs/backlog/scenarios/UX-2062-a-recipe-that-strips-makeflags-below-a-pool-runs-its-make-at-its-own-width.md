# UX-2062: a recipe that strips MAKEFLAGS below a pool runs its make at its own width

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the lane E breaker's design pass 1, round 219 (2026-12-13, P1; breakE/NOTES.txt) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py (the `strip-*` cases)

## Motivation

The test is a recipe below a trusted pool that empties or unsets MAKEFLAGS before its sub-make: brk402b's h.py,
`k=3 plus=+ mk=4.4.1 jobs=8 pool=4`.

```text
npre="MAKEFLAGS= "          main peak 24    fix2 (lane E pass 1) peak 24
npre="env -u MAKEFLAGS "    main rc 2       fix2 peak 24    (UX-1927 turns the set -u crash into a mint)
laneE/fix3 (marker + -j1)  peak 3 in both cells, but a two-job rendezvous make hangs (Attacks)
```

A wrapped make with no auth execs untouched ("No auth: untouched"), so its argv `-j8` mints a pool of its own
below the pool its ancestor joined. Invariant J1.

## Decomposition

surfaces: `bga_run_make` (`tools/jobserver/client/wrappers/_common.sh`)
guards: a strip cell (empty, unset) below a relayed pool and below a gated hand-off; 4.2.1, 4.3, 4.4.1; `+` and plain
gap: no state tells a make that an ancestor named a pool
track: judgement, which state marks "below a pool"

## Required Fix

A make below a pool whose recipe stripped MAKEFLAGS is named by the capture. Any cap must respect the recipe's
explicit opt-out, and it must never stop a build that bst alone completes (J3').

## Decision

Withdrawn from lane E in round 219, after breaker pass 2 (the session's call). The route is open.

```text
Route:     none. A recipe that strips MAKEFLAGS has opted out of the pool. The round 219 design (BGA_POOL_ABOVE on
           every auth, with UX-2011's -j1 path below it) hangs a make that needs two jobs at once (Attacks), and
           breaks J3' to keep J1. A route here must respect the opt-out; report-only is the likely shape (the
           capture names the make).
Residual:  after UX-1927, `env -u MAKEFLAGS make -jN` below a pool runs at its own N, as `MAKEFLAGS= make -jN` does on
           main and as plain make does, where main crashed (rc 2). laneE/fix5: peak 24 in both strip cells; the
           rendezvous gives rc 0.
Question:  none until a report-only route is shaped
```

## Out of Scope

- A recipe that scrubs the environment (`env -i make -j8`): no marker survives; the classifier names the make.
- Ninja, cmake and the other wrapped tools below a stripped MAKEFLAGS (`bga_run_wrapped`).
- Rejoining the pool instead of -j1: declined, a recipe that strips MAKEFLAGS has opted out of the pool and a rejoin overrides it.

## Acceptance Test

Written with the route. The rendezvous cell (breakE/rv/rv.sh) must read rc 0 in every version; the strip cells name
the make.

## Attacks

Breaker design pass 2 (round 219, base 3ed646bee; breakE/NOTES2.txt):

- **High · rendezvous.** A pool of 4 above; a recipe `env -u MAKEFLAGS make -f rv.mk -j2` (or `MAKEFLAGS= make ...`),
  where rv.mk's server target reads a FIFO its client target writes (breakE/rv/rv.sh):

  | Prototype | Result |
  |---|---|
  | plain make | rc 0 |
  | main | rc 0 with `MAKEFLAGS=`; rc 2 with the variable unset (the set -u crash) |
  | fix3 and fix4 (this row's marker plus the -j1 path) | rc 124 on 4.2.1 and 4.4.1 |
  | laneE/fix5 (lane E without this row) | rc 0 |

  A route that pins a make whose recipe opted out of the pool can stop a build that bst alone completes. That is the
  reason the route stays open and must respect an explicit opt-out.

## Outcome (round 228, 2026-12-18) — 🟢 Done

**Premise:** held, narrowed. Container, 4 cores, Python 3.13, gcc 13.3, the staged 4.2.1, 4.3 and 4.4.1 shims; base `3f39e7b10` (main after PR
349). Route: report-only (D2, Ruslan's answer pending; the recommended and
reversible default). A recipe that strips MAKEFLAGS has opted out; bga names the make and never caps it.

### The gap, measured

```text
# the hook over real makes, an injected pool, a recipe `<strip> make <width>`; read_jobserver_escapes
4.4.1  fd|fifo  `MAKEFLAGS= make -j8`, `env -u MAKEFLAGS make -j8`   own pool, width 8    (named already)
4.2.1  +|plain, outer make -j4 above:  the same -j8 cells             own pool, width 8    (named already)
4.4.1 and 4.2.1, every style:          `MAKEFLAGS= make -j`, `env -u MAKEFLAGS make -j`    no row
```

A `-jN` make below a stripped MAKEFLAGS was named through its children (they carry its own pool, a foreign word).
A bare `-j` mints no pool, so its children carry no word, and `_reason` read argv widths only for a make with a
word: an unlimited make below the pool was silent.

### After

```text
4.4.1 and 4.2.1, every style:  `<strip> make -j`   own pool, width unlimited
python -m pytest -q -n 3 tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py -k "names_width_8 or names_the_argv"
3 passed     # `strip-j8` 8, `strip-bare` unlimited, `strip-serial` (no -j) no row
pool_escapes/jobserver_escapes files, -n 4: 766 passed after the twin's frozen oracle learned the rule
```

`_reason` reads a make's argv width whether or not it carries an auth word, under a root that has one. The twin
test's frozen classifier is never edited: the test patches its `_minters` with the same one-rule extension, as it
patches `_gaps`.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | the `word is not None` condition restored | 3 of 3 (`strip-bare.bst` missing, 4.4.1 fd and fifo, 4.2.1) |
| A2 | the same, against the twin | 4 random-tree cells of `test_the_escape_reader_folds_finished_subtrees.py` |

### Deviation from the Required Fix

The rendezvous and the peak cells are unchanged by design: a stripped make still runs its own width (24 in
brk402b's cell), as under bst alone.
