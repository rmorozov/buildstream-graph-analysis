# UX-2651: `architecture.md`'s newest Verification Log entry covers `bga churn` or `bga cutoff`, not both

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's merge of #449 and #452 onto main `1c438bde`, 2026-12-22 | **Serves:** a reader trusting the log's newest entry | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_verification_log_is_true.py`

## Motivation

#449 credits `UX-1807` and #452 credits `UX-1801`, each on a branch where the other does not exist, so on the merge
neither entry covers the other's rows (`UX-1990`'s shape).

## Decomposition

surfaces: `docs/design/architecture.md` (the newest Verification Log entry)
guards: `tests/unit/test_the_verification_log_is_true.py`
gap: none - the guard reads it on any history that keeps the anchor
track: mechanical

## Required Fix

One entry covers both commands' and both contracts' rows, credited to this row, with the figures re-read.

## Out of Scope

Ordering two lanes' log entries before either lands.

## Acceptance Test

`test_the_verification_log_is_true.py` passes on the merged branch, and reverting the credit reddens it.

## Outcome (steward's merge, 2026-12-22)

**Premise:** held.

### After

The entry credits `UX-2651`, names both commands' rows, and re-reads the figures: `bga analyze --schema` 66 top-level
properties, `bga.contracts.ids()` 31.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| M1 | the entry credits `UX-1990`, the last one on main | `test_nothing_landed_after_the_commit_the_entry_credits` |

### Deviation from the Required Fix

None.
