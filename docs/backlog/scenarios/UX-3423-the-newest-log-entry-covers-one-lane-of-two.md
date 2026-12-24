# UX-3423: `architecture.md`'s newest Verification Log entry covers `bga blast` or `bga moves`, not both

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the join of round 298 with main 984364401, 2026-12-24 | **Serves:** a reader trusting the log's newest entry | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_verification_log_is_true.py`

## Motivation

Round 298 credits `UX-3414` and main credits `UX-1815`, each on a branch where the other does not exist, so on the join
neither entry covers the other's row (`UX-3067`'s shape).

## Decomposition

surfaces: `docs/design/architecture.md` (the newest Verification Log entry)
guards: `tests/unit/test_the_verification_log_is_true.py`
gap: none - the guard reads it on any history that keeps the anchor
track: mechanical

## Required Fix

One entry covers both lanes, credited to this row, with the figures re-read.

## Out of Scope

Ordering two lanes' log entries before either lands.

## Acceptance Test

`test_the_verification_log_is_true.py` passes on the joined branch, and crediting `UX-3414` reddens it.

## Outcome (session, 2026-12-24)

**Premise:** held.

### After

The entry credits `UX-3423`, names the rows of both lanes, and re-reads the figures: `bga analyze --schema` 66 top-level
properties, `bga.contracts.ids()` 33.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| M1 | the entry credits `UX-3414` | `test_nothing_landed_after_the_commit_the_entry_credits` |

### Deviation from the Required Fix

None.
