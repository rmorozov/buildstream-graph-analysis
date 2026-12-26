# UX-2433: two pool books read too softly: a dropped `_put` under K, and a ticket count after an OSError

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 235 (lane F), the breaker's suspects on UX-2236 and UX-2356, 2026-12-20 (unreproduced) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3760; the guard is that row's

## Motivation

Two suspects the breaker named and did not reproduce:

1. A token `bst_scheduler`'s own `_put` drops while the keeper's latch reads `K` (UX-2236) is folded into the killed
   tree's unseen loss, so the final row reads `balanced: null` with `unknown: lost unseen` where a drop bga itself
   made should read `False`.
2. An `OSError` on the ticket FIFO leaves `jobserver_pool.tickets_booked` an int that may be one short (UX-2356).
   `docs/guides/cli.md` (the `tickets_booked` sentence, ~1376) already says the count is then a lower bound "at most
   one ticket unbooked", but the report carries no mark saying which run that is, so an exact count and a lower bound
   read alike.

## Decomposition

surfaces: `tools/jobserver/bst_scheduler.py` (`_put`), `tools/jobserver/ledger.py` (the final row's verdict),
`tools/jobserver/controller.py` (`tickets_booked`)
input classes: `_put` OSError under K, D and N latches; ticket FIFO EIO before and after the last ticket
guards: one seeded cell per suspect, written as the repro

## Required Fix

Reproduce each. If (1) holds, a drop bga's own `_put` made reads `balanced: False`, never folded into `lost unseen`.
If (2) holds, the final row says the count is a lower bound (for example `tickets_booked_exact: false`).

## Out of Scope

The killed-tree reckoning itself (UX-2236) and the ticket protocol (UX-2221).

## Acceptance Test

Two cells in `tests/unit/test_a_killed_trees_unseen_loss_reads_null.py` (container): a `_put` refused under K reads
`False`; a ticket FIFO OSError marks the count. Each, or a pasted run showing the suspect does not reproduce.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3760`](UX-3760-the-pool-s-books-give-a-wrong-verdict-when-a-row-a-witness-or-a-holder-is-missing.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
