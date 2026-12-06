# UX-1829: a held signal re-raised at a refund's exit drops its ledger row

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 202's breaker (reasoned, not reproduced) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

Under `_signals_held` on the main thread, a held signal is re-raised at the block's exit: after `_put_tokens`
booked the debt, before the `drain`/`leaked`/`repaid` row and `tokens_refilled`. The tokens stay right; the final
row's `refills` reads low. 973fd4d6 can be cut at the same point.

## Decomposition

surfaces: `_send_home` and `_repay` in `tools/jobserver/broker.py`; `_signals_held` in `tools/jobserver/_io.py`
guards: a signal held over each refund, raised at the exit
gap: the row is written after the held block
track: bounded - reproduce first

## Required Fix

Reproduce; then the row is written inside the held block, or `refills` is booked with the write.

## Out of Scope

SIGKILL.

## Acceptance Test

A real SIGINT held over each refund: the ledger has its row and the final row's refills match. Mutation: the row after the block again (red).
