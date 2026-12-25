# UX-1846: an eval option carries a MAKEFLAGS width the scan never reads

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's deep breaker on 7e737b80 (brk-c15 F2, /mnt/project-files/steward-breaker-2026-12-04/brk-c15/REPORT.md) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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
