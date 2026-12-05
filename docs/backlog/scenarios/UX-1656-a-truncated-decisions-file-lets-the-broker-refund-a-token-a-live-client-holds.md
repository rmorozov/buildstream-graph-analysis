# UX-1656: a truncated decisions file lets the broker refund a token a live client holds

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1642` | **Found by:** the steward's breaker pass on the integrated round, 2026-12-04 (`worldlog.py`, `seed4808_world.txt`, /mnt/project-files/steward-breaker-2026-12-04/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

Harness seed 4808: `_repay refunded 1 for ('E','a.bst'), which lost 0`. The twin `a.bst#2` exits; decisions.jsonl is
truncated after the primary `a.bst` wrote its row and before the broker read it, so `_live['a.bst']` stays empty, the
token goes unclaimed (`tools/jobserver/broker.py:252`), and `_expire_unclaimed` (`broker.py:490`) refunds it as
`sandbox_exit` while client c11 still holds it: a minted token. The ledger tail stops refunding after a restart
(`UX-1642`); the decisions reader has no such gate. 1 of 5001 seeds (0..5000).

Round 195 (`seedwhy.py`, its scratchpad): seeds 7362 and 10808 are this shape - twin `b.bst#2` exited, decisions
truncated (gen 1), `_live['b.bst']` empty, `_expire_unclaimed` refunding 3 and 2 while a live b.bst client holds
them (7362 green under `02686548`'s `audit.py`, the breaker read: `_proc_text`'s opens shift the stream). Seed
7468's `surplus 1 > the 0 clients minted` is its sibling: decisions gen 2, b.bst owed `unclaimed` 2, a byte drained
as surplus.

## Decomposition

surfaces: the decisions reader and `_expire_unclaimed` in `tools/jobserver/broker.py`
guards: a decisions.jsonl truncate or replace between a client's decision row and the broker's read, with a twin sandbox
gap: the ledger tail gates refunds after a restart; the decisions reader does not
track: judgement — what proves a token unheld once the decisions are lost

## Required Fix

After the decisions reader restarts on a truncate or a replace, `_expire_unclaimed` refunds nothing it cannot prove
unheld, as the ledger tail does.

## Out of Scope

Rows lost to the truncate itself, which `UX-1642` reads as unknown.

## Acceptance Test

`python3 -m tests.jobserver_harness 4808 4809`: green. Mutation: let `_expire_unclaimed` refund after a restart (red).

## Outcome
