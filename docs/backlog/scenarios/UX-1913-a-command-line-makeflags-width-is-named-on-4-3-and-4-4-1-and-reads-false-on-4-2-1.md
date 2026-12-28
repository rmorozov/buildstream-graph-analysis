# UX-1913: a command-line MAKEFLAGS width is named on 4.3 and 4.4.1 and reads false on 4.2.1

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker brk392f on a5bdbe9d (C1, C1b; /mnt/project-files/steward-breaker-2026-12-04/brk392f/REPORT.md) and Codex r4814223498 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — read again on `e9256cf33` and gone; no code changed here

## Motivation

`pool_escapes.jobs_word` reads a command-line `MAKEFLAGS=-j8` (also `:=`, `+=`, `-kj8`, `--jobs=6`) as make's own
width. 4.3 and 4.4.1 reset on it (937 real escapes in brk392f's cells), 4.2.1 does not (541 of main's 686 false
rows). The UNREAD rule tried on #392 waited for a foreign auth under make, which make never exports for a
command-line override: 156 of 156 escaping runs went unnamed, so #392 reverted to main's reader.

## Decomposition

surfaces: `jobs_word` (`pool_escapes.py`), the record's make version or child-seen width
guards: `=`, `:=`, `+=`, `-kj8`, `--jobs=6` on the command line, on 4.2.1, 4.3 and 4.4.1, wrapper on and `off`
gap: the record names no make version
track: judgement — which evidence the record carries

## Required Fix

A command-line MAKEFLAGS width is named on the makes that reset on it and not on 4.2.1, from evidence the record
carries (make's version, or the width a child of make actually saw), never from the assignment alone.

## Out of Scope

The wrapper's own handling of a dropped MAKEFLAGS width (`UX-1852`).

## Acceptance Test

brk392f's C1 cells: every escaping run on 4.3 and 4.4.1 named, 0 of 60 false rows on 4.2.1. Mutation: the version
evidence ignored (red on 4.2.1).

## Outcome (round 325, 2026-12-26) — 🟢 Done

No longer happens on main. No code changed in this round, so no mutation.

Read again on `e9256cf33` (gone): jobs_word(['MAKEFLAGS=-j8']) reads ''. Ungated 4.4.1 resets are named at sandbox scope (flags/t9.py). preflight_word still labels 8, a label only.

```text
1913 jobs_word='' preflight='8' width=None
gated False {'ceiling': 4} {'escape.bst': ['sandbox over the ceiling'], ...}
```

Control: pool_escapes.py at 20c4c2767^ (before UX-1859) on the same words printed '8'
