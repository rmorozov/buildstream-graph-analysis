# UX-1544: a dead host wrapper's `('c', n)` tokens are neither refunded nor named in the broker's final row

**Priority:** High | **Status:** 🟡 In Progress | **Depends on:** `UX-1534` | **Found by:** the round-184 lane A walk (`UX-1529`, `UX-1530`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_dead_vault_holders_key_reused_by_the_next_sandbox_leaves_the_books.py` — pins the `Violation` until `UX-1534` lands

## Motivation

The seed walk was red at `72a6d6d18`, before round 184, on seeds 94, 1133, 1717 and 2056 (the lane A note also lists
2873). A dead host wrapper's `('c', n)` tokens leave the books neither refunded nor named in the broker's final row, so
the final balance does not close. At head the same seeds are not red: the park points moved, so the walk no longer
reaches the window. The walk's runner is not in the tree (`UX-1539`), so the figures are the round's record, not a
rerun.

## Decomposition

surfaces: the broker's token accounting for a dead host wrapper in `tools/jobserver/`
guards: a dead wrapper's `c` tokens are refunded, and the final row names them
gap: a window in which a wrapper's `c` tokens are lost without a row
track: judgement

## Required Fix

Refund a dead host wrapper's `('c', n)` tokens and name them in the broker's final row, so the final balance closes on
every seed the Motivation lists.

## Out of Scope

The park points themselves; re-deriving the walk's seed list (`UX-1539`).

## Acceptance Test

A named seed test at the pre-move park points (fixed, not the head's) is red at `72a6d6d18`'s accounting on seeds 94,
1133, 1717 and 2056 and green after the fix. Mutation: drop the refund line, and the test reddens.

## Outcome

## Outcome (round 185, 2026-12-04) — 🟡 open at base, blocked on `UX-1534`

**Premise:** falsified in its mechanism — no seed's lost `('c', n)` is a host wrapper's. `('c', n)` is a holder that
drew from the vault; in every replayed seed it is a vault-bound sandbox's holder whose key `(pid, inv, pidns)` the
next sandbox's first wrapper reused whole: `UX-1534`'s mechanism, which `test_1534_...` pins at base.

### The gap, measured

`tests.jobserver_harness.walk` per named seed, as `sweep` runs it, in a scratch worktree at each tree; the books read
at the failing `final` row:

```text
tree       seed  final row                                lost unit  its holder key          dies in  key reused by
72a6d6d18    94  controller names 0 of a 6 shortfall     ('c', 0) 3  (5, '3002', ns 2002)    g.bst    n.bst's client 14
6e27c8abf    94  (the same)
6e27c8abf  1133  broker names 0 of a 1 shortfall         ('c', 0) 1  (5, '3001', ns 2001)    p.bst    h.bst's client 12
6e27c8abf  1717  broker names 0 of a 2 shortfall         ('c', 2) 2  (6, '3003', ns 2003)    p.bst    g.bst's client 16
25727897d  2211  broker names 0 of a 3 shortfall         ('c', 0) 2  (5, '3001', ns 2001)    p.bst    b.bst's client 16
25727897d  2573  broker names 0 of a 5 shortfall         ('c', 0) 3  (5, '3001', ns 2001)    p.bst    d.bst's client 13
2056, 2873 green at all three; 2211, 2573 green at 72a6d6d18 and 6e27c8abf; 94, 1133, 1717 green at 25727897d
```

At `096c0fd03` `python3 -m tests.jobserver_harness 0 3000` reads `0 red of 3000`: the seeds no longer reach it. The
window is open there; two hand schedules replay it with fixed steps, not the seeded walk, and pass at `096c0fd03`
(a copy of the file run in a `096c0fd03` checkout: `2 passed in 0.23s`):

- seed 94's: no broker; the audit ticks 3 times while the reuser admits - its namespace has no member in sight and
  its `inv` is alive, so nothing proves the holder dead; the reuser's release closes the key; `controller final
  row names 0 of a 3 shortfall`.
- seed 1717's: the broker grants a proxied reuser on a scan that reads its pid 1 non-dumpable (`*`); `broker final
  row names 0 of a 2 shortfall`.

### Not fixed here

The refund the Required Fix asks for needs the key to survive the reuse - `UX-1534`'s start-time key in
`_HolderTail`, the lines this lane's track A edits. A 1532-style merge (mutation M1) is not enough: it fixes seed 94's
shape and leaves 1717's red, because the proxied reuser's sandbox exit closes the merged key with nothing refunded.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| M1 | `_HolderTail._apply` carries a sandbox key's prior too (`earlier = self.outstanding.get(key)`) | seed 94's: DID NOT RAISE; 1 failed, 1 passed |
| M2 | `_holder_is_gone`: a namespace with no member in sight reads dead (`pid not in (in_ns or set())`) | both: `assert 3 == 0`, `assert 2 == 0`; 2 failed |
| M3 | `*` unknown ignored (`if pidns in unknown:`) | none: 2 passed - the empty namespace (M2's gate) holds it too |

