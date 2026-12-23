# UX-2821: a client that takes between the final row's vault count and its ledger read is counted twice

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 261's joined head, the merge steward's breaker, beside round 249's on the same file and class (`UX-2414`), 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/jobserver/controller.py` · ordering

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`_write_final` counts the vault, then reads the ledger. A client still alive that takes a token and writes its row in
between is in both counts: the row reads `balanced: false` and nothing is lost. `_cut_short` does not excuse it, `unseen` is
-1. `stoprace.py TREE PAUSE N` in `/mnt/project-files/merge-steward/joint-472-474-breaker/`, the steward's readings:

```text
main, a 0.02 s pause between the two       63 of 300
main joined with rounds 258 and 261, none  1 of 4000
```

## Decomposition

surfaces: `_write_final` in `tools/jobserver/controller.py`
inputs: a take, or a give-back, between the count and the read; none
gap: two reads of a moving pool are summed as one

## Required Fix

Decide how the final knows the pool stood still between its two reads (a second count, or the acquire count before and
after); where it did not, it reads again a bounded number of times, then `null`.

## Out of Scope

Stopping the clients before the final row.

## Acceptance Test

`stoprace.py` with the pause reads no `false` in 300; a real surplus still does. A mutation that drops the second read
reddens the guard.
