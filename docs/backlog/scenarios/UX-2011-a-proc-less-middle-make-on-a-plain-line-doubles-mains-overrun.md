# UX-2011: a /proc-less middle make on a plain line doubles main's overrun

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker brk402b on #402 `a51d6297` (2026-12-07, failure 1; `/mnt/project-files/steward-breaker-2026-12-04/brk402b/REPORT.md`); filed 2026-12-08 from the backlog overview | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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

## Out of Scope

The `+` middle line's 32 on main (pre-existing; the same invariant, separate row if it outlives this one). The gate's
coverage of this cell, `UX-1856`.

## Acceptance Test

brk402b's harness (`h.py`, third level) on the head: the plain-middle noproc cells read peak <= 16 in 9/9, vault 3/3,
rc 0. Mutation: restore the unconditional `700,700` rewrite, and the guard reads 32.

## Outcome
