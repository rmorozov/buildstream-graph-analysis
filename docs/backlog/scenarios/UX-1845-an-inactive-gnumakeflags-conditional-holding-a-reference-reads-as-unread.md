# UX-1845: an inactive GNUMAKEFLAGS conditional holding a reference reads as unread

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Codex on the steward's catch-up of #392 (7e737b80, comment 4813226278) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_classifier_reads_the_width_make_uses.py` (the `MAKEFLAGS=-j8`, `GNUMAKEFLAGS=`, `GNUMAKEFLAGS?=-j$(N)` row)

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

## Outcome (round 203, 2026-12-05) — 🟢 Done

`_assignment` returns `(name, op, UNREAD)` for a `$`/`\` value; `jobs_word` marks it unread after the `?=` check.
The row reads `8` from both readers; `test_an_assignment_make_expands_or_runs_is_left_to_make` now asserts
`jobs_word` too (22 passed). Mutations: `_assignment` back to `UNREAD` (2 of `read_and_dropped` red); the unread
branch removed (10 red, `jobs_word` raising on the string). Deviation: none.

## Note (round 203, 2026-12-06) - superseded for evidence

`be52263d7` makes any assignment that holds a width `UNREAD` in `jobs_word`'s evidence (the architecture review's
amendment 2, N5), so this row's `8` reads `?` either way; the `$`-value rule it added only parts '' from `UNREAD`.
