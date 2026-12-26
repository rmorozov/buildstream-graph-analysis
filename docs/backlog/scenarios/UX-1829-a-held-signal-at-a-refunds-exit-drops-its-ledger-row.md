# UX-1829: a held signal re-raised at a refund's exit drops its ledger row

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 202's breaker (reasoned, not reproduced) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3763; the guard is that row's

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

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3763`](UX-3763-guards-of-the-pool-and-the-process-that-cannot-fail-on-what-they-name.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): Real SIGINT at a refund write. Without a capture_owner the drain row is lost; on the product path (capture_owner + PoolShutdown) all rows land, so only ownerless callers meet it.

```text
ownerless: {'event': 'leaked'} {'event': 'final'} refills 'drain_back': 0   (uninjected: drain + leaked, 1)
owned:     drain, leaked, final refills {'sandbox_exit': 1, ..., 'drain_back': 1}
```
