# UX-2822: architecture.md says only builder slots set the wall

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** review 60, 2026-12-23 | **Serves:** R1 | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_verification_log_is_true.py` holds the entry; the sentence itself has none

## Motivation

`UX-2841`'s last commits replay every recorded slot and changed "builder slots set the wall" to "slots set the wall" in
`cli.md` and `CHANGELOG.md`, for a run can be short of download slots. `architecture.md` kept the old words:

```text
$ git grep -c "builder slots set the wall" a3c2c979e -- docs/design docs/guides
a3c2c979e:docs/design/architecture.md:2
```

## Decomposition

surfaces: `docs/design/architecture.md`

## Required Fix

The `bga whatif` row says slots, with a Verification Log entry of its own.

## Out of Scope

The older entry, which is a record of its day.

## Acceptance Test

`git grep "builder slots set the wall" docs/design` finds only the older log entry, and
`python3 -m pytest tests/unit/test_the_verification_log_is_true.py` passes.

## Outcome (round 261, 2026-12-23) — 🟢 Done

The row says slots. The entry credits this row, since the guard refuses a change to the document that no entry covers.

**Mutations:** no new guard. The existing one reddened on the same change without an entry (1 failed, 11,374 passed).

**Deviation:** none.
