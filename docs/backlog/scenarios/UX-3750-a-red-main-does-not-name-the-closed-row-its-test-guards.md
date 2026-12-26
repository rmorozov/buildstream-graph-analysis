# UX-3750: a red main does not name the closed row whose guard failed

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the retros of 2026-12-14 and 2026-12-21, carried twice; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** the merge steward | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `process` · ours

**Guard:** none — open, no guard named yet

## Motivation

A closed row names its guard. When that test fails on main later, nothing connects the two, so the sighting is written down by hand or not at all. The retro of 2026-12-21 found
a test that guards four closed rows red on main with no row naming it; on 2026-12-25 two more sightings, of `UX-3667` and `UX-3295`, stayed owed in a hand-over note.

## Decomposition

surfaces: `tools/dev_red_ledger.py`, the rows' `Guard:` and `Flake:` fields
inputs: a test named by no row, by one, by several; an open and a closed row; a cancelled run
track: judgement: where it is said, in the run's summary or the ledger

## Required Fix

A red test on main is reported with each row that names its file, and says when the row is closed.

## Out of Scope

Reopening a row by itself: a person judges that. Retrying the test, which hides the sighting.

## Acceptance Test

Given a junit with one failing file that guards a closed row, the report names that row; a file no row names is reported as unnamed.
