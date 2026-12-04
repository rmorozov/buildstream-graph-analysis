# UX-1657: a dead zero-token holder is never closed

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker pass on the integrated round, 2026-12-04 (`realaudit.py`, /mnt/project-files/steward-breaker-2026-12-04/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

A `bga-token` whose budget expired writes `acquire tokens:0`; SIGKILLed then, it has no release row.
`_put_tokens(fd, 0).landed == 0` hits `if not landed: continue` (`tools/jobserver/controller.py:405`,
`broker.py:374`, `388`), so the hold stays open, is re-tested every pass and counted in every final row's `holders`.
`realaudit.py` (compiled `token.c`, ~60 SIGKILLs over 6 s): 8 of 8 final rows read `holders` 14-29 with
`outstanding 0`. Conservation held in all 8.

## Decomposition

surfaces: the dead-holder loops in `tools/jobserver/controller.py:405` and `broker.py:374`, `388`
guards: a SIGKILLed client whose last row is `acquire tokens:0`
gap: `landed == 0` skips the close, so the hold is re-tested forever
track: judgement — whether a `closed` row with zero tokens is a refund the audit counts

## Required Fix

Close a dead holder that owes zero tokens with a `closed` row instead of skipping it.

## Out of Scope

Holders that owe tokens, which the refund path already closes.

## Acceptance Test

A unit test: a dead pid with `acquire tokens:0` leaves `holders` 0 after one audit pass. Mutation: restore the
`continue` (red).

## Outcome
