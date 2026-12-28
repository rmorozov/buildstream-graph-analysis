# UX-1916: a make escape in a command-line MAKEFLAGS value is read as a reference

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker brk392h on #392 (c4005670, H1 and M1; /mnt/project-files/steward-breaker-2026-12-04/brk392h/REPORT.md) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — read again on `e9256cf33` and gone; no code changed here

## Motivation

#392's two-expansion classifier (`/mnt/project-files/wrappers-lane-206/classifier-from-392/classifier-c4005670-on-9ba153e7.patch`) took make's fixed escapes for references: `\x` (make drops the backslash),
`$$` (a literal `$`) and a trailing `\`. `MAKEFLAGS=-\j8`, `=-k\j8`, `+=-\j8` and `=-j8 -j$$` read UNREAD, so a make
that resets to 8 under a pool of 4 is unnamed (90 of 90 runs; main names all 90). M1, same cause: `=-j8 -\j3` reads 8
where make forces 3. #392 shipped main's classifier instead.

**Priority, 2026-12-25:** High until the gate; Ruslan lowered it to Medium. `jsgate.so` feeds the pool such a make mints (`UX-1854`), so the unnamed
make runs past the pool only where the gate does not load (`UX-2045`).

## Decomposition

surfaces: `_REFERENCE`, `_folds_width` (`pool_escapes.py`)
guards: `\x`, `$$`, a trailing `\`, an escaped blank, beside and inside a -j, on 4.4.1 and 4.3
gap: an escape is substituted like a reference
track: judgement — unescape as make's decode does before the two reads

## Required Fix

A value's escapes are read as make reads them; only a real reference can make a width unknown.

## Out of Scope

A width that needs make's version (`UX-1913`, `UX-1915`).

## Acceptance Test

brk392h's H1 and M1 cells: every reset make named at make's width. Mutation: escapes substituted again (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

No longer happens on main. No code changed in this round, so no mutation.

Read again on `e9256cf33` (gone): Real ungated capture of 'MAKEFLAGS=-\j8' (4.4.1, pool 4): named at sandbox scope. Gated: fed by the pool, no row.

```text
gated False {'ceiling': 4} {'escape.bst': ['sandbox over the ceiling'], ...}
gated True {'ceiling': 4} {}
```

Control: pool_escapes.py at 20c4c2767^ (before UX-1859) on the same words reads '8' for the word; the t9 run with no ceiling prints {} (row depends on the ceiling)
