# UX-1665: truncating the ledger and its acquires count together leaves an unexplained False

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's deep breaker on e685ac37 (`both.py`, /mnt/project-files/steward-breaker-2026-12-04/brkc3/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`UX-1643` explains an erased acquire row by a count kept in `<ledger>.acquires`, in the same writable directory.
`both.py` (pool 3, a live client holding 2, vault 1): ledger truncated alone reads `balanced None`, unknown "the
ledger lost acquire rows...", erased 1 (correct); ledger and count truncated together read `balanced False`, unknown
None, outstanding 0, debt 0: a 2-token deficit with no reason, the pre-`UX-1643` behaviour.

## Decomposition

surfaces: the `.acquires` read in `tools/jobserver/audit.py` and the final row
guards: ledger alone, count alone, both truncated, count shrunk between reads
gap: a vanished count reads as no count
track: judgement — what the final row says when its witness is cut

## Required Fix

A count that went backwards or vanished between reads is itself a reason: the final row says the ledger was cut,
never `balanced False` with no reason.

## Out of Scope

A sandbox writing chosen bytes into the count.

## Acceptance Test

`both.py both`: `balanced None` with an unknown naming the cut. Mutation: ignore the count's shrink (red).
