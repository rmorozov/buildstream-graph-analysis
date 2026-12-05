# UX-1831: one failed ledger read books a real give-back as surplus

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1663` | **Found by:** round 202's breaker on the UX-1663 review fix (`f3287b737`, Codex P2 on PR 397) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`f3287b737` makes `_counts` unknown when a refresh reads no ledger, so a mint after a failed read stays surplus. The
cost is the other side: one EIO on the drain's `took` or `gave` open books a real repayment of 2 `unclaimed` tokens
as surplus 2. The final row then reads surplus 2 and a `leaked` 2, and the pool runs 2 short until stop (twin3 setup,
fault on open 1 or 2: vault 1, surplus 2; no fault: vault 3, surplus 0). A drain while the tail is past `_TAIL_MAX`
does the same (reproduced only with `_TAIL_MAX` scaled to 520 B). The pool never runs over: the error is on the safe side.

## Decomposition

surfaces: `_drain_proxy` and `_book_drain` in `tools/jobserver/broker.py`
guards: one EIO on `took`, one on `gave`, a tail past `_TAIL_MAX`, a mint after a failed read (`f3287b737`'s guard)
gap: an unknown count decides at once instead of waiting for a good read
track: judgement

## Required Fix

A drain whose counts are unknown holds its bytes undecided and books them at the next good read; a mint stays surplus.

## Out of Scope

A mint while tokens are owed `undrained` (`UX-1823`).

## Acceptance Test

Repros under `/mnt/project-files/round-202-filings/ux1831/` read surplus 0, vault 3 under each fault; `f3287b737`'s
guard stays green. Mutation: book an unknown drain at once again (red).
