# UX-1852: a dropped MAKEFLAGS width adds make's first-word dash before expansion

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker pass 4 on 03327d6b (brk-c15 R2, /mnt/project-files/steward-breaker-2026-12-04/brk-c15/pass4/REPORT.md) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`make 'MAKEFLAGS=$(J) -j8' J=-n` on main: the wrapper drops `-j8` and writes the value back as `MAKEFLAGS=-$(J)`,
because it applies make's "first word with no `-` is switches" rule before make expands the word. make then reads
`--n`, the dry run is lost, and the recipes run (pass 4, main `b05a49b2`). A backslash-dash first word does the same.

## Decomposition

surfaces: `bga_make_mf` (`_common.sh`)
guards: `$(J)`, `${J}`, `\-n` first words, with and without a literal -j after them, on 4.2.1, 4.3 and 4.4.1
gap: make applies the `-word` rule after expansion
track: judgement — keep a first word that holds `$` or `\` as written, or lead with a lone `-`

## Required Fix

Dropping a -j from a MAKEFLAGS value never changes what its other words mean to make.

## Out of Scope

The GNUMAKEFLAGS spelling, which main does not read (`UX-1851`).

## Acceptance Test

`'MAKEFLAGS=$(J) -j8' J=-n` under a pool of 4: no recipe runs, rc 0. Mutation: the fix undone (red).

## A first attempt, reverted

Keeping the first word as written and an emptied append as `MAKEFLAGS+=-` failed brk392f (a5bdbe9d): 4.3 re-applies
its inherited `-j4` past `+=-` (E1, two sibling sub-makes peak 8 under 4), and `$(E) kj8 -j3` written as
`$(E) kj8 -` reads `-kj8` once expanded (X1, peak 8). A fix keeps main's drop of an emptied append and never lets a
switch word become first.
