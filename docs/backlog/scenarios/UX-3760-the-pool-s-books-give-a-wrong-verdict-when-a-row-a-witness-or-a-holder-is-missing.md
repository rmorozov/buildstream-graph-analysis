# UX-3760: the pool's books give a wrong verdict when a row, a witness or a holder is missing

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `pool` · wrong-figure, `pool` · wrong-element

**Guard:** none — open, no guard named yet

## Motivation

The final row says `balanced: true`, `false` or null from rows that a full disk, a cut ledger, a signal or a reused pid can take away. Each case below is rare; together they mean that `false` does not prove a lost token and `true` does not prove a whole pool.

The lines that wait with it: `dev_lows.py --group pool wrong-figure`, `dev_lows.py --group pool wrong-element`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-1820`](UX-1820-a-sandbox-that-cuts-the-ledger-and-its-count-before-any-tail-read-leaves-no-witness.md) a sandbox that cuts the ledger and its acquires count before any tail reads them leaves no witness. *Seen again: erasure witness lives where the sandbox can cut it.*
- [`UX-1823`](UX-1823-a-mint-while-tokens-are-owed-undrained-is-absorbed.md) a mint while an element's tokens are owed undrained is absorbed. *Seen again: undrained tokens retire byte for byte, mint or not.*
- [`UX-1833`](UX-1833-the-erased-count-returns-to-zero-once-one-acquire-regrows-it.md) UX-1665's erased count returns to 0 once one acquire regrows the count. *Seen again: erased count is a max, not a sum.*
- [`UX-2081`](UX-2081-a-late-tagged-row-is-refunded-twice.md) a late tagged row is refunded twice. *Seen again: exit pays or refunds holds by tag, not tenure.*
- [`UX-2084`](UX-2084-a-refused-closed-row-splits-the-readers.md) a refused `closed` row splits the readers. *Seen again: a close whose row is refused still closes in memory.*
- [`UX-2085`](UX-2085-an-unstamped-holders-reused-pid-reads-alive-at-the-final-read.md) an unstamped holder's reused pid reads alive at the final read. *Seen again: unstamped holder has no identity beyond its pid.*
- [`UX-2350`](UX-2350-a-tick-that-outlives-stops-join-books-after-the-final-row.md) a tick that outlives stop's join books a move after the final row. *Filed after 2026-12-13, not run again.*
- [`UX-2352`](UX-2352-a-shim-row-lost-to-a-full-filesystem-leaves-no-unrecorded-mark.md) a shim row lost to a full filesystem leaves no unrecorded mark. *Filed after 2026-12-13, not run again.*
- [`UX-2433`](UX-2433-two-pool-books-read-too-softly-a-dropped-put-under-k-and-a-ticket-count-after-an-oserror.md) two pool books read too softly: a dropped `_put` under K, and a ticket count after an OSError. *Filed after 2026-12-13, not run again.*
- [`UX-2820`](UX-2820-a-bst-that-catches-the-signal-and-exits-by-itself-reads-unbalanced.md) a bst that catches the signal and exits by itself still reads unbalanced. *Filed after 2026-12-13, not run again.*
- [`UX-2821`](UX-2821-a-client-that-takes-between-the-finals-count-and-its-read-counts-twice.md) a client that takes between the final row's vault count and its ledger read is counted twice. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `tools/jobserver/broker.py`, `audit.py`, `controller.py`, `ledger.py`; the stop in `tools/bst_native_build_tracer.py`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

Every verdict rests on evidence that the sandbox cannot cut and that names its holder; where a row or a holder's identity is missing, the verdict is null with that reason.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each joined row's case as a cell of one table: the final row reads the truth or null with a reason, never the wrong `true` or `false`. Trusting a missing row again reddens the cells.
