# UX-2011: a /proc-less middle make on a plain line doubles main's overrun

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker brk402b on #402 `a51d6297` (2026-12-07, failure 1; `/mnt/project-files/steward-breaker-2026-12-04/brk402b/REPORT.md`); filed 2026-12-08 from the backlog overview | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_proc_less_middle_makes_inner_pools_are_named.py

## Motivation

Three levels, pool 4 (FIFO vault 3 bytes plus the implicit token): an outer wrapped make 4.4.1 `-j8` runs 2 plain
recipes `noproc.sh make -f o.mk -j8` (4.4.1, `/proc` replaced by an empty tmpfs). Each runs 2 plain recipes
`make -f in.mk -j8`.

```text
head a51d6297   peak 32   9/9 (inner level noproc, remounted /proc or inherited; inner 4.2.1, 4.3, 4.4.1)
main 5219b728   peak 16   8/8
c388a190        peak 16   3/3
vault 3/3, rc 0, no hang
```

The middle wrapper turns the dead `fifo:/proc/self/fd/700` into `700,700` (`bga_noproc_pair`, ca0b822c). The relay is
unavailable, so the middle make joins that pair, and make 4.4 closes a pair for plain lines. Each inner make then runs
its own `-j8`. On main the middle make ran its own `-j8` FIFO pool and the inner relays capped inside it. With the
middle line `+`, head and main both peak 32 (pre-existing). Invariant I1, peak <= pool: both break it, and this head
doubles the overrun.

## Decomposition

surfaces: `bga_noproc_pair`, `bga_run_make` (`tools/jobserver/client/wrappers/_common.sh`)
guards: the 3-level noproc plain-middle cells, inner 4.2.1/4.3/4.4.1, plain and `+`
gap: a pair that a 4.4 make closes for plain lines leaves the inner makes with no pool and no relay
track: judgement — keep the relay for a noproc middle, or give plain lines a width they can read

## Required Fix

A make whose auth the wrapper rewrote for a `/proc`-less root never runs its plain-line children wider than the
pool: peak <= 4 in the cells above, or no worse than main's 16 where the pool cannot reach them.

## Decision

Withdrawn from lane E in round 219, after breaker pass 2. The route is open.

```text
Route:     none in this lane. The inner makes run an explicit argv `-j8`. The only cap below a refused pool is -j1
           (laneE/fixJ: peak 4 in these cells), and -j1 hangs a make that needs two jobs at once (attack R: rc 124,
           against rc 0 for plain make and main). The session ruled that a recipe's explicit choice outranks J1 (J3').
           Under UX-2012's route (laneE/fix5) the noproc plain middle reads peak 32 and the 4.2.1 plain middle 24, as
           on main 59e80833e. Each inner make runs at its own -j8, as with bst alone.
Open:      - report-only: the capture names each inner make's own pool;
           - or a pool the middle's plain lines can read, which needs /proc in the middle (a fresh description of
             fd 700).
           Neither is shaped here.
Question:  is an explicit width below an unreachable pool to be reported (recommended) or capped at the risk of a hang?
```

## Out of Scope

The `+` middle line's 32 on main (pre-existing; the same invariant, separate row if it outlives this one). The gate's
coverage of this cell, `UX-1856`.

- Makefile text that sets a width below a refused pool: a makefile `MAKEFLAGS`/`GNUMAKEFLAGS` assignment,
  `MAKEFILES`, `--eval`, `-E`, and an argv `GNUMAKEFLAGS=-j8` on 4.3. Each peaks at 8, as on main (attack M1). The
  wrapper cannot read makefile text. A follow-up row would have jsgate take its fail-closed path under
  BGA_POOL_ABOVE when no auth reopens.
- A recipe that scrubs the environment (`env -i`): BGA_POOL_ABOVE does not survive (UX-2062's residual).
- make's own `jobserver unavailable: using -j1` line under a refused auth: plain make prints it for closed fds too.

## Acceptance Test

brk402b's harness (`h.py`, third level) on the head: the plain-middle noproc cells read peak <= 16 in 9/9, vault 3/3,
rc 0. Mutation: restore the unconditional `700,700` rewrite, and the guard reads 32.

## Attacks

Breaker design pass 1 (round 219, base 3ff665c50, laneE/fix2; breakE/NOTES.txt). Each finding was answered in the
revised -j1 route; the withdrawal makes most of them moot:

- **H2 · High.** The unset-MAKEFLAGS crash on the no-auth route. Answered by UX-1927's `:=`.
- **M1 · Medium.** Makefile text (`--eval`, `-E`, `MAKEFILES`, a makefile `MAKEFLAGS +=`, an argv `GNUMAKEFLAGS` on
  4.3) reaches its width below a refused auth, peak 8 as on main. Moot: widths are now kept.
- **M2 · Medium.** make's warning on a no-auth, no-width make below a refusal. Moot: there is no marker.
- **L2 · Low.** The quadratic rewrite. Answered by UX-1927's bga_mf_split.
- **P1 · pre-existing High.** A stripped MAKEFLAGS below a pool mints. Now UX-2062, withdrawn too.

Breaker design pass 2 (base 3ed646bee, breakE/p2/fix4; breakE/NOTES2.txt), with the architect's repro:

- **High (rendezvous).** `env -u MAKEFLAGS make -f rv.mk -j2`, whose server target reads a FIFO the client writes:
  plain make gives rc 0; fix3 and fix4 give rc 124 on 4.2.1 and 4.4.1 (breakE/rv/rv.sh). The same hang hits this
  row's own -j1 route below a refused auth (laneE/rvr/rvr.sh): closed `8,8` and a wrapped 4.2.1's plain line give
  rc 124 on fixJ, against rc 0 for plain make and main. **Answer:** withdrawn.
- **Medium.** bga_env_width missed `--jobs=N`, `--jobs N` and GNUMAKEFLAGS (peak 8). Fixed in fixJ (peak 1), then
  moot: no environment width is read.
- **Low.** A false width on `-I/opt/jdk/include`. fixJ scanned the letters and stopped at one that takes an
  argument; moot.
- **Low.** A -j1 parent pinned an explicit child width (peak 1 with the marker, 8 without). Moot: there is no
  marker.

## Outcome (round 228, 2026-12-18) — 🟢 Done

**Premise:** held. Container, 4 cores, Python 3.13, gcc 13.3, the staged 4.2.1, 4.3 and 4.4.1 shims; base `3f39e7b10` (main after PR
349). Route: report-only, the Decision's recommended answer and Ruslan's 12-13 card
(below an unreachable pool an explicit -jN is kept and reported, never capped).

### The gap, measured

```text
# the hook over the cell: wrapped 4.4.1 -j8 -> 2 x `unshare -Urm` + tmpfs /proc `make -f o.mk -j8` -> 2 x plain
# `make -f in.mk -j8`, 8 jobs of 0.4 s each, FIFO pool of 4
inner 4.4.1, plain middle   rc 0  peak 32  ran 32  vault 3/3
inner 4.4.1, + middle       rc 0  peak 32  ran 32  vault 3/3
inner 4.2.1, plain middle   rc 0  peak 32  ran 32  vault 3/3
inner 4.2.1, + middle       rc 0  peak 32  ran 32  vault 3/3
escapes: 2 rows per cell, `own pool`, argv unread, 71 descendants each (every inner make and its jobs)
```

Each inner make runs its own `-j8`, as under bst alone (J3'); the capture already names the subtree, argv unread
because the hook reads no `/proc/self/cmdline` there. Nothing in the tree had pinned that naming.

### After

```text
python -m pytest -q -n 4 tests/unit/test_a_proc_less_middle_makes_inner_pools_are_named.py   4 passed in 1.81s
```

No code change: the guard holds rc 0, every job run, the vault's seed and the escape rows over every job.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | `_foreign`'s unresolved comparison against the nearest resolved ancestor dropped | 2 of 4 (`[]`: no row) |

Two mutations of mine did not discriminate and are not guards: `_foreign`'s resolved-id comparison and its
root-word comparison (4 passed each); the inner makes' children carry `-2,-2`, which only the ancestor comparison
reads.

### Deviation from the Required Fix

Report-only: peak 32 stays, not 16 or 4. A cap is `-j1` below a refused pool, which hung the rendezvous (attack R).
