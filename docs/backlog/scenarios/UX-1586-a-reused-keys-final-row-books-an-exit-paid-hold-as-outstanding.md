# UX-1586: a reused key's final row books an exit-paid hold as outstanding

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1552` | **Found by:** the round-185 breaker on `d792eb0a4` (`f1final.py`), 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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

## Outcome
