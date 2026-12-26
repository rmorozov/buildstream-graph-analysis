# UX-1915: a GNUMAKEFLAGS width is named on 4.2.1, and a `-j+8` on 4.3, where make keeps the pool

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1913` | **Found by:** the steward's breaker brk392g on #392 (9ba153e7, B1; /mnt/project-files/steward-breaker-2026-12-04/brk392g/REPORT.md) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — read again on `e9256cf33` and gone; no code changed here

## Motivation

`jobs_word` reads a command-line GNUMAKEFLAGS width as make 4.4.1 does. make 4.2.1 never resets on one (brk392g: 30 of
30 false `own pool` rows for `=-j8`, `=-j`, `+=-j8`), and 4.3 and 4.2.1 refuse `-j+8` where 4.4.1 reads 8 (6 of 6
false). Main reads no GNUMAKEFLAGS at all, so these are rows main never wrote. `#392`'s bounded fix answered `?=`,
`:::=` and a trailing blank; these need make's version, which the record does not carry.

## Decomposition

surfaces: `jobs_word` (`pool_escapes.py`), the record's make version (shared with `UX-1913`)
guards: GNUMAKEFLAGS `=`, `+=`, a bare `-j`, `-j+8`, on 4.2.1, 4.3 and 4.4.1
gap: the record names no make version
track: judgement — the same evidence `UX-1913` chooses

## Required Fix

A GNUMAKEFLAGS or `-j+N` width is named only on the makes that reset on it.

## Out of Scope

A MAKEFLAGS width on 4.2.1 (`UX-1913`).

## Acceptance Test

brk392g's B1 cells (`cbatch.py out_c1.txt`, `out_t.txt`): 0 false rows on 4.2.1 and for `-j+8` on 4.3; 4.4.1's
GNUMAKEFLAGS escapes still named. Mutation: the version evidence ignored (red on 4.2.1).

## Outcome (round 325, 2026-12-26) — 🟢 Done

No longer happens on main. No code changed in this round, so no mutation.

Read again on `e9256cf33` (gone): No GNUMAKEFLAGS assignment is read. An argv option -j+8 still reads 8 (not the row's GNUMAKEFLAGS spelling; 4.3 behaviour on it not run).

```text
1915 jobs_word='' preflight='' width=None
1915b ['-j+8'] jobs_word='8' width=8
```

Control: none (the reading was added on unmerged #392)
