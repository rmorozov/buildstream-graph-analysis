# UX-1838: a tagged acquire that read the vault shrinks the element's proxy room

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1663` | **Found by:** round 202's breaker on UX-1663 review 2 (`da6aae6e7`); the steward's breaker on PR 397 named it a suspect | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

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

## Decision

The architect's, 2026-12-11, on main a9a73860, v3 after breaker passes 1 and 2 (brk213: no High open). Prototype diffs: (/mnt/project-files/laneC-round-214/laneC-protoA-v3.diff, /mnt/project-files/laneC-round-214/laneC-protoBC-v3.diff).

```text
Route:     `_of` counts a row whose `_source(fifo, own)` names `element` - a fifo naming its proxy, or no fifo and
           `element` its own; a vault or foreign row counts in no proxy's room. No pid map in counts.
Rejected:  `own or fifo` (today: a twin's vault acquire shrinks a.bst's room); dropping `element` (a pre-UX-1721 row
           with no fifo would count nowhere and a mint after it would be absorbed).
Files:     tools/jobserver/broker.py (`_of` 319-321); tests/unit/test_a_proxy_token_is_refunded_once_by_the_fifo_it_left.py
           (two cells)
Size:      45 (1 product)
Guard:     /mnt/project-files/round-202-filings/ux1838/test_brk.py's test_honest_giveback_with_tagged_vault_acquire_mid_drain
           and _before_drain, ported (`_jsonl` inlined): surplus 0; the test_1663_* guards stay green.
           test_mint_with_acquire_row_after_gave stays out (UX-1823; red on main and the prototype alike).
Mutation:  `(own or self._fifo_of.get(fifo)) == element` again: both cells red, surplus 2 (measured).
Class:     product (R4)
Invariant: a proxy's room (lent in + released - acquired - drained) counts only bytes that entered or left that proxy.
Proof:     "did these tokens leave e's proxy" -> the row's `fifo` (as UX-1835); `acquired`/`released` are written by the
           broker thread's tail refresh only.
Split:     track A, commit 2 of 4.
Question:  none
```

## Attacks

The lane's two design passes are in UX-1832's `## Attacks` (brk213, 2026-12-11). This row's: none blocked it; each answered in the Decision above or filed.
