# UX-3067: `architecture.md`'s newest Verification Log entry covers `bazel_clients.py` or `bga whatif`'s slots, not both

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the join of PR 485 with main fa46ef014, 2026-12-23 | **Serves:** a reader trusting the log's newest entry | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_verification_log_is_true.py`

## Motivation

PR 485 credits `UX-3063` and main credits `UX-2822`, each on a branch where the other does not exist, so on the join neither
entry covers the other's row (`UX-2651`'s shape).

## Decomposition

surfaces: `docs/design/architecture.md` (the newest Verification Log entry)
guards: `tests/unit/test_the_verification_log_is_true.py`
gap: none - the guard reads it on any history that keeps the anchor
track: mechanical

## Required Fix

One entry covers both rows, credited to this row, with the figures re-read.

## Out of Scope

Ordering two lanes' log entries before either lands.

## Acceptance Test

`test_the_verification_log_is_true.py` passes on the joined branch, and crediting `UX-3063` reddens it.

## Outcome (session, 2026-12-23)

**Premise:** held.

### After

The entry credits `UX-3067`, names both rows, and re-reads the figures: `bga analyze --schema` 66 top-level properties,
`bga.contracts.ids()` 31.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| M1 | the entry credits `UX-3063` | `test_nothing_landed_after_the_commit_the_entry_credits` |

### Deviation from the Required Fix

None.
