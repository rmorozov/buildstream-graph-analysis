# UX-2350: a tick that outlives stop's join books a move after the final row

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** breaker design pass 2 on UX-2140's Decision (round 231, 2026-12-19), `scratchpad/q/brk2/b5_stopjoin.py`; pre-existing on main b1386cade | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3760; the guard is that row's

## Motivation

A tick stalled 4 s outlives `PoolController.stop()`'s 3.25 s join: stop returns `stopped=False`, its `final` row says the
worker outlived the join, and the resumed tick then writes a control row (on the prototype, a `from: ticket` booking,
pool 2->1) after `final`. The books stay whole; a reader that stops at `final` misses the move.

## Decomposition

surfaces: `tools/jobserver/controller.py` `tick`/`stop`
guards: a tick released after stop's join timed out writes no row past `final`
gap: nothing stops the tick thread from appending after stop has written `final`
track: judgement: a stopped flag the tick checks before its row, or `final` written by whichever of the two ends last

## Required Fix

No control row lands after the `final` row, and a move a late tick makes is still booked in `final`.

## Out of Scope

Making a stalled tick return sooner.

## Acceptance Test

A tick paused past stop's join, then released: the ledger's last row is `final`, and its pool agrees with the vault.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3760`](UX-3760-the-pool-s-books-give-a-wrong-verdict-when-a-row-a-witness-or-a-holder-is-missing.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
