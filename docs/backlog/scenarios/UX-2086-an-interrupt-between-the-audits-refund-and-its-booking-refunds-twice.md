# UX-2086: an interrupt between the audit's refund and its booking refunds twice

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1650` | **Found by:** breaker brk213 pass 1, suspect (`sigint_audit.py <tree> <dir> vault`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3763; the guard is that row's

## Motivation

A SIGINT delivered after the stop audit's `_put_tokens` lands and before `settle` closes the hold leaves the hold open; the capture's Ctrl-C path calls `stop` again, and the second audit refunds it again: `python3 -I /mnt/project-files/laneC-round-214/rep/sigint_audit.py <tree> <dir> vault` reads vault 5 of 4 on main and on the lane C prototype. `_Shutdown._stop_each` writes `balanced None, unknown: stop raised`, so no false verdict was reached; the pool still runs over.

## Decomposition

surfaces: the refund in `Broker._audit_wrapper_leaks` and `PoolController.audit_leaks`
guards: SIGINT at each line between the write and the booking, then a second stop
gap: UX-1650 holds signals around exit refunds, not around the audit's
track: judgement

## Required Fix

The audit's write and its `settle` are one step under `_signals_held()`, as UX-1650 made the exit refund.

## Out of Scope

Signals in the broker thread (they cannot raise there).

## Acceptance Test

`sigint_audit.py vault` and `proxy` read vault 4. Mutation: the write outside `_signals_held()` again (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3763`](UX-3763-guards-of-the-pool-and-the-process-that-cannot-fail-on-what-they-name.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): sigint_audit.py calls Broker.stop twice: vault 5 of 4. Through capture_owner + PoolShutdown, which never reruns a begun stop: vault 4, final unknown.

```text
sigint_audit vault: RESULT vault vault 5 proxy 0 pool 4
owned (PoolShutdown twice): vault 4 proxy 0 pool 4
```
