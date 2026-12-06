# UX-1838: a tagged acquire that read the vault shrinks the element's proxy room

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1663` | **Found by:** round 202's breaker on UX-1663 review 2 (`da6aae6e7`); the steward's breaker on PR 397 named it a suspect | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`Broker._of` attributes a row by its `element` before its `fifo`, so a twin's acquire tagged `a.bst` that read the
vault (`fifo` `0:0`) counts against a.bst's proxy room. An honest give-back of 3 `unclaimed` tokens with such a
2-token row in the counts books surplus 2 (room 3 + 3 - 5 = 1). On `06a71e104` only a row landing before the drain
did this; `da6aae6e7` (`max(took, gave)` acquired) widens it to a row landing before the drain ends. Safe side: the
pool is never over; the final row names a mint no client made. Repro:
`/mnt/project-files/round-202-filings/ux1838/test_brk.py::test_honest_giveback_with_tagged_vault_acquire_mid_drain`
(and `..._before_drain`).

## Decomposition

surfaces: `_of` and `_book_drain` in `tools/jobserver/broker.py`
guards: a tagged vault acquire before and during an honest give-back
gap: a row's element says whose build it is, its fifo says which pool it drew from
track: judgement

## Required Fix

The proxy room counts only rows whose `fifo` is the element's proxy; a row with no `fifo` falls back to its element.

## Out of Scope

A mint whose acquire row lands after the drain (`UX-1823`).

## Acceptance Test

Both repros read surplus 0; `da6aae6e7`'s guard stays green. Mutation: attribute by element first again (red).
