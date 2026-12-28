# UX-1845: an inactive GNUMAKEFLAGS conditional holding a reference reads as unread

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Codex on the steward's catch-up of #392 (7e737b80, comment 4813226278) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — read again on `e9256cf33` and gone; no code changed here

## Motivation

`pool_escapes.width('make MAKEFLAGS=-j8 GNUMAKEFLAGS= GNUMAKEFLAGS?=-j$(N) N=16')` returned None and `jobs_word`
`?`, where make reads 8: `_assignment` named a `$` value unread before `jobs_word` saw that the `?=` sets nothing.
The wrapper read 8 (its `?=` gate runs first).

## Decomposition

surfaces: `_assignment`, `jobs_word` (`pool_escapes.py`)
guards: an inactive `?=` holding `$` or `\`, after a set word, in `ASSIGNED`; every `UNREAD` row read by `jobs_word`
gap: the unread verdict ran before the `?=` check
track: bounded

## Required Fix

A `$` or `\` in a value is unread only where the assignment sets anything; `jobs_word` agrees with `bga_mw`.

## Out of Scope

The wrapper, which already reads it.

## Acceptance Test

The row above in `ASSIGNED`, and every `UNREAD` row read by `jobs_word` as by the wrapper. Mutation: `_assignment`
returning `UNREAD` for such a value (red).

## Outcome (round 203, 2026-12-05) — reverted

`_assignment` returns `(name, op, UNREAD)` for a `$`/`\` value; `jobs_word` marks it unread after the `?=` check.
The row reads `8` from both readers; `test_an_assignment_make_expands_or_runs_is_left_to_make` now asserts
`jobs_word` too (22 passed). Mutations: `_assignment` back to `UNREAD` (2 of `read_and_dropped` red); the unread
branch removed (10 red, `jobs_word` raising on the string). Deviation: none.

## Reopened

The steward's breaker brk392g on 9ba153e7 (`/mnt/project-files/steward-breaker-2026-12-04/brk392g/REPORT.md`) found
the classifier below worse than main's: a command-line `MAKEFLAGS+=` holding `$` or `\` read UNREAD whole drops the
literal -j8 4.3 and 4.4.1 reset on (A1, peak 8 under 4), and GNUMAKEFLAGS gives false rows on 4.2.1 (B1).
`pool_escapes.py` went back to main's; the work is `/mnt/project-files/wrappers-lane-206/classifier-from-392/`.

## Outcome, closed (round 325, 2026-12-26) — 🟢 Done

No longer happens on main. No code changed in this round.

Read again on `e9256cf33` (gone): jobs_word and width on the row's words: no UNREAD '?' verdict exists; no assignment text is read.

```text
1845 jobs_word='' preflight='8' width=None
```

Control: none (the old main reader read '8' too: the fault was on unmerged #392)
