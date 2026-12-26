# UX-1918: an assignment the classifier cannot read leaves the width it replaced

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker brk392h on #392 (c4005670, B2; /mnt/project-files/steward-breaker-2026-12-04/brk392h/REPORT.md) and Codex r4817053732 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — read again on `e9256cf33` and gone; no code changed here

## Motivation

`GNUMAKEFLAGS=-j8 GNUMAKEFLAGS:::=-k` and `GNUMAKEFLAGS=-j8 GNUMAKEFLAGS!=echo -k` keep the pool on 4.4.1 (peak 4,
6 of 6 each) but read 8: an unread assignment sets a flag and keeps the earlier fold. Codex found the same with
`GNUMAKEFLAGS=-j8 GNU$(X)MAKEFLAGS=-k X=` on make 4.3.

## Decomposition

surfaces: `jobs_word` (`pool_escapes.py`)
guards: `!=`, `:::=` and a name holding a reference after an earlier width, both names
gap: an unread assignment does not invalidate the fold it may replace
track: judgement — an unread assignment makes the fold it may name unknown

## Required Fix

An assignment the classifier cannot read makes every fold it could replace unknown.

## Out of Scope

A width that needs make's version (`UX-1913`, `UX-1915`).

## Acceptance Test

brk392h's B2 cells and Codex's argv read UNREAD (no row). Mutation: the fold kept (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

No longer happens on main. No code changed in this round, so no mutation.

Read again on `e9256cf33` (gone): jobs_word on GNUMAKEFLAGS=-j8 GNUMAKEFLAGS:::=-k reads '' (was 8 on the unmerged branch).

```text
1918 jobs_word='' preflight='' width=None
```

Control: none (GNUMAKEFLAGS was never read on main)
