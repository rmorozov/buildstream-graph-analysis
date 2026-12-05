# UX-1722: a wrapper audit's shortfall leaves the two readers apart

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1585` | **Found by:** the round-195 verifier, F2 (`shortfall_reach.py`, `test_rc_attack.py`, round-195 scratchpad) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

A wrapper audit's `leaked` row with a `shortfall` (the vault took less than the dead holder owed) closes the hold in
`audit._HolderTail` and re-opens the unpaid rest (`_closing`, `UX-1457`); `ledger._Pairing` ignores `shortfall`
and closes the hold whole. The report and the auditing tail then name different open holds. Same at `02686548`.

```text
# f2.py (round-195 scratchpad agent-a39bbd77ca645893d): acquire 3, then
# {"event": "leaked", "tokens": 1, "seq": 1, "of": "a.bst", "shortfall": 2} on its key; track-b2 and 02686548 alike
tail outstanding {(5, '300', 'pid:[9]'): ('make', 2, 'a.bst')} holds {(5, '300', 'pid:[9]'): [(1, 2, 'make', 'a.bst')]}
pairing open []
```

The walk never writes one: `shortfall_reach.py` over seeds 0-600 counted 17 `shortfall` rows, every one a
sandbox exit's (`pid` null), so `readers_check` (`UX-1585`) cannot reach it.

## Decomposition

surfaces: `_Pairing.take` in `tools/jobserver/ledger.py`
guards: a wrapper audit's `leaked` row with a `shortfall`, in both readers
gap: `_Pairing` reads `tokens` and `of`, never `shortfall`
track: bounded

## Required Fix

`_Pairing.take` (`tools/jobserver/ledger.py`) keeps a `shortfall`'s unpaid rest open, as `_closing` does: the holds
through `seq` closed, the rest one hold first among its element's.

## Out of Scope

A sandbox exit's `shortfall` (`pid` null, no holder key); the harness writing a wrapper-audit shortfall.

## Acceptance Test

`f2.py`'s two rows: the tail, a fresh tail and `_paired_holds`' end name the same open hold, 2 tokens. Mutation:
`_Pairing` ignores `shortfall` again (red).

## Outcome
