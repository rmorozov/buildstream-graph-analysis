# UX-1586: a reused key's final row books an exit-paid hold as outstanding

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1552` | **Found by:** the round-185 breaker on `d792eb0a4` (`f1final.py`), 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`, `tests/unit/test_each_review_reproduction_replays_under_the_harness.py`

## Motivation

A dead untagged hold (element `""`) of `m.bst`'s sandbox is paid by `m.bst`'s exit refund (`leaked`, `m.bst`, 3).
When `o.bst`'s sandbox reuses the namespaced key, the `Broker` closes `o.bst`'s own scope (`of: o.bst`) and keeps
the `""` hold open, so its final row counts the paid 3 as outstanding. The breaker's `f1final.py` (round-185
scratchpad `brk185b/`, the `UX-1552` F1 shape: ceiling 4, `stamped=False`), at `0104cb4e3` plus the UX-1534
breaker-2 tree; the same at the base, per the breaker:

```text
{'event': 'leaked', 'element': 'm.bst', 'tokens': 3}
{'event': 'final', 'source': 'controller', 'pool': 3, 'vault': 0, 'outstanding': 3, 'debt': 0, 'balanced': None, 'ceiling': 4}
{'event': 'closed', 'element': 'o.bst', 'tokens': 0, 'of': 'o.bst', 'seq': 2}
{'event': 'final', 'source': 'broker', 'pool': 3, 'vault': 3, 'outstanding': 3, 'debt': 0, 'balanced': True, 'ceiling': 4}
vault 3 pool 3 violations []
```

The tokens are right (vault 3, pool 3); the books are not: vault + outstanding = 6 > ceiling 4, and `balanced`
reads True.

## Decomposition

surfaces: `tools/jobserver/broker.py` (`_closed_tail`, the exit refund's scope), `tools/jobserver/audit.py`
(`_HolderTail.close`)
guards: after a sandbox exit refund, no hold that refund paid stays outstanding under a reused key
gap: the broker's final row names a paid hold as outstanding; vault + outstanding exceeds the ceiling
track: judgement (whether the exit refund closes the untagged scope, or `balanced` checks vault + outstanding)

## Required Fix

The broker's final row after the F1 shape reads outstanding 0, or `balanced` False whenever vault + outstanding
exceeds the ceiling.

## Out of Scope

The token counts, which are right; a tagged reused hold (`UX-1552`).

## Acceptance Test

A unit test replaying `f1final.py`'s schedule asserts the broker's final `outstanding` + `vault` ≤ `ceiling`.
Mutation: the fix reverted reddens it (red).

## Outcome (round 195, 2026-12-04) — 🟢 Done

**Premise:** held — the broker's final row read balanced True with vault + outstanding past the ceiling.

### The gap, measured

```text
# f1final.py rebuilt (UX-1552 F1 schedule, ceiling 4, stamped=False), at 02686548f
{'event': 'leaked', 'element': 'm.bst', 'tokens': 3}
{'event': 'final', 'source': 'controller', 'pool': 3, 'vault': 0, 'outstanding': 3, 'debt': 0, 'balanced': None, 'ceiling': 4}
{'event': 'closed', 'element': 'o.bst', 'tokens': 0, 'of': 'o.bst', 'seq': 2}
{'event': 'final', 'source': 'broker', 'pool': 3, 'vault': 3, 'outstanding': 3, 'debt': 0, 'balanced': True, 'ceiling': 4}
$ python3 -m tests.jobserver_harness 0 6000 --release UX-1586     # UX-1585's check, vault + outstanding <= ceiling
35 red: 33 of them that check (seed 390 among them, no reused key: one sandbox's untagged holds), 2356, 4808
```

### After

```text
{'event': 'final', 'source': 'broker', 'pool': 3, 'vault': 3, 'outstanding': 3, 'debt': 0, 'balanced': False, 'ceiling': 4}
$ python3 -m tests.jobserver_harness 0 2000; ... 2000 4000; ... 4000 6000
0 red of 2000
1 red of 2000      2356 Violation: books {...} sum to 10, pool 9         (UX-1650, red at 02686548f)
1 red of 2000      4808 Violation: _repay refunded 1 for ('E', 'a.bst')  (UX-1656, red at 02686548f)
```

The session's ruling, the Required Fix's alternative: the broker's verdict is also False when the controller row's
`ceiling` is an int and vault + outstanding passes it; None stays None, a row with no ceiling is untouched. The
controller needs no change: its verdict, vault + outstanding == pool, is already False past the ceiling (pool <=
ceiling - 1). The walk (`readers_check`) asserts no final row past its ceiling reads balanced, always; the strong
invariant, no final row past the ceiling, is kept out by `UX-1721` (the hold's close, filed), pinned by
`test_1721_an_exit_paid_untagged_hold_stays_outstanding`. Guard: the F1 schedule and seed 390's one-sandbox shape.

A draft that closed the exited sandbox's untagged holds by `inv` instead is UX-1721's Motivation: it broke seeds
2540 and 3443.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | the ceiling check dropped from the broker's verdict | `test_a_final_row_whose_books_pass_the_{ceiling,pool}_is_not_balanced[f1final-reused-key, seed-390-one-sandbox]`: 2 failed (`assert True is False`); walk seed 4763: `a broker final row reads balanced, vault + outstanding 11 > 10` (1 of the 33) |

### Review (round 195): the pool, not the ceiling

The session's second ruling: the verdict is not True whenever vault + outstanding > pool (`bool` excluded) - the
controller's own rule; True already needs `lent` and `debt` 0. The walk's check reads the same rule.
`test_359_973` pinned True on the 1-token F1 shape (pool 3, vault 3, outstanding 1: a's exit-paid untagged hold,
UX-1721); it now pins False.

```text
# the 1-token F1 shape (`_exit_paid_untagged(takes=(1,))`) under the ceiling rule (6a9981dc's, mutation B1)
{'source': 'broker', 'ceiling': 4, 'pool': 3, 'vault': 3, 'outstanding': 1, 'lent': 0, 'debt': 0, 'balanced': True}
# after: False; the seeded-low (ceiling 16, pool 3, vault 3, a hold of 3) False too, True under B1
$ python3 -m tests.jobserver_harness 0 2000; ... 2000 4000; ... 4000 6000
0 red of 2000 / 1 red of 2000 (2356, UX-1650) / 1 red of 2000 (4808, UX-1656) - no seed with correct books red
```

| # | mutation | reddened |
|---|---|---|
| B1 | the broker's verdict back to the ceiling | `[f1-one-token]`, `test_a_seeded_low_pools_final_row_counts_the_pool_not_the_ceiling`: 2 failed, 2 passed; `test_359_973`: 1 failed |
| B2 | the walk's check back to the ceiling | `test_the_walk_reddens_a_final_row_balanced_past_its_pool`: 1 failed (DID NOT RAISE) |

### Deviation from the Required Fix

The alternative taken, per the session; the hold stays outstanding until UX-1721. `test_the_walks_readers_check_...`
moved its rows into its decorator: a module-level binding of "closed" reddened `test_the_closed_index_reads_as_one`.

```text
$ make lint
1236 files already formatted
```
