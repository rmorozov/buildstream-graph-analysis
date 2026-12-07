# UX-1656: a truncated decisions file lets the broker refund a token a live client holds

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1642` | **Found by:** the steward's breaker pass on the integrated round, 2026-12-04 (`worldlog.py`, `seed4808_world.txt`, /mnt/project-files/steward-breaker-2026-12-04/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

## Outcome (round 193, 2026-12-04) — 🟢 Done

**Premise:** held — after a decisions restart, `_expire_unclaimed` refunded a token client c11 still held.

### The gap, measured

```text
$ python3 -m tests.jobserver_harness 4808 4809      # main 02686548f
1 red of 1
4808 Violation: _repay refunded 1 for ('E', 'a.bst'), which lost 0
```

### After

```text
$ python3 -m tests.jobserver_harness 4808 4809
0 red of 1
```

`_Cursor` now counts `restarts`, carried across reads and raised each time `_read_rows` starts a file over (a
truncate or a replace). Once the broker's decisions cursor has restarted, `_expire_unclaimed` refunds nothing. An
unclaimed token stays claimable by the element's next sandbox, and `Broker.stop` still repays it as
`sandbox_exit` once bst has exited. Nothing short of stop proves such a token unheld: the lost row could be any
running sandbox of the element. The cost is a pool that runs up to that element's unclaimed tokens short until stop.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | let `_expire_unclaimed` refund after a restart (`if False: return`) | `test_the_walk_that_found_it_is_green[4808]`, 1 |

`test_a_truncate_and_a_replace_each_count_as_a_start_over` holds the counter itself, and A1 cannot redden it.
The opposite direction, `if True: return` (never expire), reddens the existing
`test_a_missing_remainder_no_sandbox_claims_is_refunded_after_one_read`, so the path with no restart stays held.

### Deviation from the Required Fix

The gate is blanket and never resets: after one start over, no unclaimed token expires for the broker's life, where
the ledger tail gates per holder. A per-element proof would need each sandbox's nonce, which the lost rows held.
