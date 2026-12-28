# UX-1846: an eval option carries a MAKEFLAGS width the scan never reads

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's deep breaker on 7e737b80 (brk-c15 F2, /mnt/project-files/steward-breaker-2026-12-04/brk-c15/REPORT.md) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-1848; the guard is that row's

## Motivation

`make --eval=GNUMAKEFLAGS=-j8` (4.4.1) and `--eval=MAKEFLAGS+=-j8` (4.3) peak 8 under a pool of 4, 10/10, on main
too: the scan eats `--eval`'s value unread, and with `-j3` beside it the relay runs and make resets inside it.
`-E GNUMAKEFLAGS=-j8` the same. Oracle: 4.4.1 resets on `--eval=GNUMAKEFLAGS=-j8` but not `MAKEFLAGS+=`/`:=`; 4.3
on all four spellings; 4.2.1 on none. `jobs_word` reads '' / '3'.

**Priority, 2026-12-25:** High until the gate; Ruslan lowered it to Medium. `jsgate.so` feeds the pool such a make mints (`UX-1854`), so this is left
where the gate does not load: a static make, or a musl or older glibc sandbox (`UX-2045`).

## Decomposition

surfaces: `bga_make_walk`/`bga_make_word` (`_common.sh`), `jobs_word` (`pool_escapes.py`)
guards: `--eval=`, `--eval <w>`, `-E<w>`, `-E <w>` × MAKEFLAGS/GNUMAKEFLAGS × the operators, on 4.2.1/4.3/4.4.1
gap: an eval's text is makefile syntax, wider than a command-line assignment
track: judgement — read a single assignment, leave any other eval to make named on stderr (UX-1711's branch)

## Required Fix

An `--eval` or `-E` text that sets MAKEFLAGS or GNUMAKEFLAGS never yields a make wider than the pool.

## Out of Scope

Makefile text the build itself evaluates.

## Acceptance Test

The four spellings under a pool of 4 on each make: peak ≤ 4. Mutation: the fix undone (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-1848`](UX-1848-a-makeflags-value-make-expands-to-a-width-escapes-the-pool.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): harness flags/h.py, pool of 4, 12 jobs, wrappers on PATH; --eval=GNUMAKEFLAGS=-j8 (4.4.1, 4.3), --eval=MAKEFLAGS+=-j8 (4.3), -j3 -E GNUMAKEFLAGS=-j8: 8 without gate, 4 with.

```text
1846-evalGNU 4.4.1/4.3 gate=1 peak=4 | gate=0 peak=8
1846-evalMF 4.3 gate=1 peak=4 | gate=0 peak=8 (4.4.1: 4/4)
1846-j3-E 4.4.1/4.3 gate=1 peak=4 | gate=0 peak=8 relay
```
