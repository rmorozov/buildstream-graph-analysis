# UX-2310: the relay books test's audit pays a holder whose release lands after its read

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** main's bst-tests on `2346e988`, `test_relay_mains_hand_off_never_mints[no kill]`: "a mint: vault 4 at most, 4 + -1", 2026-12-18 (backlog overview, lane H) | **Serves:** R4 | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** test_a_minted_pools_books_hold_under_every_fault.py

## Motivation

The test's `Audit` reads the ledger, then tests each owed pid's liveness. A holder that writes its release row and
exits between the two is paid a refund it already returned: the vault reads one past its seed and the books close at
`-1`. `_gone_holders` (`tools/jobserver/audit.py`) re-reads the tail after the liveness test for exactly this; the
stand-in did not, so main redded on a race the product does not have.

## Required Fix

The stand-in judges liveness first, then re-reads the ledger and pays only a pid judged gone that the second read
still shows owed: a gone pid writes no more rows, so the second read is final.

## Out of Scope

The relay's own hand-off order (UX-1910); `_gone_holders`, which already re-reads.

## Acceptance Test

With a 50 ms sleep between the ledger read and the liveness test, the old stand-in reds `[no kill]` with a mint and the
fixed one passes all nine cells (container).

## Outcome (round 229, 2026-12-18) — 🟢 Done

**Premise:** held for the test, falsified as a books defect: the relay's books are whole; the stand-in audit raced.

### The gap, measured

```text
# the stand-in's window widened: time.sleep(0.05) between the ledger read and the liveness test
$ for i in 1 2 3; do pytest -n0 -q "tests/unit/test_a_minted_pools_books_hold_under_every_fault.py::test_relay_mains_hand_off_never_mints"; done
E   AssertionError: no kill: a mint: vault 6 at most, 6 + -3
E   AssertionError: no kill: a mint: vault 9 at most, 9 + -6
E   AssertionError: no kill: a mint: vault 6 at most, 6 + -3
```

Main's red was the same shape one token wide (`vault 4 at most, 4 + -1`): a `leaked` row for a holder whose release row
landed after the read, so the refund doubled a token the holder had returned. `_gone_holders` re-reads after its
liveness test (`if not judged or holders.refresh() is None`); only the test's copy of the audit did not.

### After

```text
# the same 50 ms, before the second read and, separately, between the first read and the liveness test
9 passed in 13.24s / 13.20s / 13.18s          9 passed in 13.34s / 13.39s / 13.17s
$ pytest -n0 -q ...::test_relay_mains_hand_off_never_mints        # unwidened
9 passed in 17.78s
```

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | the old order (read, then liveness) with the 50 ms window | `[no kill]` mint, 3 of 3 runs; four J1 cells beside it |

The guard is the test file's own nine cells: the change is to its instrument, so the mutation is the instrument's.
The same window reds the three `test_a_daemon_holding_the_lifeline_never_holds_the_outer_recipe` cells with
`(sleep 20 &), make SIGKILLed: running + free 7, vault 6`, #426's red byte for byte (UX-2235, filed on that branch);
fixed, 3 passed. UX-2235's cause is this row's.

### Deviation from the Required Fix

None. Priority Medium, not the overview's High: the High assumed a books defect.
