# UX-1831: one failed ledger read books a real give-back as surplus

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1663` | **Found by:** round 202's breaker on the UX-1663 review fix (`f3287b737`, Codex P2 on PR 397) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`f3287b737` makes `_counts` unknown when a refresh reads no ledger, so a mint after a failed read stays surplus. The
cost is the other side: one EIO on the drain's `took` or `gave` open books a real repayment of 2 `unclaimed` tokens
as surplus 2. The final row then reads surplus 2 and a `leaked` 2, and the pool runs 2 short until stop (twin3 setup,
fault on open 1 or 2: vault 1, surplus 2; no fault: vault 3, surplus 0). A drain while the tail is past `_TAIL_MAX`
does the same (reproduced only with `_TAIL_MAX` scaled to 520 B). The pool never runs over: the error is on the safe side.

The seeded walk is blind to it: 0 red in 10200 default seeds (0-200, 2000-12000); with REAP_P 0.9, REUSE_P 1.0,
TORN_P 0.3 it reds once in 1000 (seed 286, `surplus 2 > the 1 clients minted`, an EIO on the drain's first `refresh`
open; steward's breaker on PR 397, `/mnt/project-files/steward-breaker-2026-12-04/brk397/variant_sweep.py`). The guard
must be a scripted repro, not a seed.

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

## Decision

The session's, 2026-12-22, on main b3d24cb11 (lane J: UX-1831, UX-2083, UX-2043; prototype measured, then built).

```text
Route:     A drain whose counts were not read (`_HolderTail.unread`, never a restart) parks the bytes that need them:
           `unclaimed` tokens move to a debt cause `undecided`, one per byte in hand, never repaid as such. `_settle`
           drains that proxy again each tick and `_book_drain` books them on the first good read: within the proxy's
           room `drain_back`, past it `surplus` and the token back to `unclaimed`. Bytes past `unclaimed` are surplus
           at once: no count could place them. Stop drains once more, then books what is still unread as surplus.
           An exit's expiry pays `unclaimed` alone, so a parked byte's token is never paid; a claim lends `unclaimed`
           alone, and the parked ones wait for that sandbox's exit.
Rejected:  - leaving the bytes in the proxy when the first count fails: the second can fail after they are read;
           - writing them back: a live client reads them again, and a mint is laundered;
           - booking against the last good counts: `f3287b737`'s mint reads as a repayment.
Files:     tools/jobserver/broker.py (`_drain_proxy`, `_book_drain`, `_settle`, `_repay`, `stop`);
           tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py; tests/jobserver_harness.py
Size:      70
Guard:     the twin give-back with one EIO on `took`, one on `gave`, a tail past `_TAIL_MAX`: surplus 0, vault 3; a mint
           after a failed read, then a good one: surplus, whichever drain reads it.
Mutation:  an unread drain booked at once (red); a parked byte booked home whatever the room (red).
Class:     product (R4)
Invariant: vault + proxies + held + debt = pool + mints not yet named, at every step; an exit token goes home once: for
           its byte, or for its holder's death, never both, and never while a process holds it. A byte is surplus only
           when a good read of the ledger leaves it no room.
           Walk: tests/jobserver_harness.py, its EIOs on both counts.
Proof:     "Was this byte released or minted?" - the ledger's rows for this FIFO, read whole: room = lent in + released -
           acquired - drained. A release row lands before its bytes (`token.c`), so a good read after the byte has it;
           a later good read has it too, and an acquire landed since took a byte that was not drained.
Split:     one track, one file.
Question:  none
```
