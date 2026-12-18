# UX-2185: cut release 0.7.1, patch

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2181 | **Found by:** Ruslan, "start thread for main fixes and then issue new release 0.7.1" (2026-12-14) | **Serves:** R8 | **Topic:** contracts | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** test_a_release_records_a_contract_state.py

## Motivation

The newest release is 0.7.0 (2026-12-07, closed-row marker 1567). Since then the jobserver batch (lanes A-H) closed
rows and no contract moved: there is no Unreleased row, so the state is 0.7.0's and the kind is `patch`. main was red
on its 3.11 cell for its last three pushes; UX-2181..UX-2184 close that and the load and network flakes beside it.
Gates:

- **Review**: review 50 carries marker 1600, at or after 1567.
- **Walk**: [`walk-seed-9.md`](../../audits/walk-seed-9.md), 2026-12-14, after the candidate `fde8c8c2` (2026-12-11).

## Required Fix

Release guide §"Cutting one": a 0.7.1 row, `patch`; 0.7.0 frozen with its digest; the body from `bga release-notes`;
the version in `bga/__init__.py` and `pyproject.toml`. The tag `v0.7.1` is Ruslan's, after main is green on all four
Pythons.

## Out of Scope

The rows that go into 0.7.1 are their own; pull requests stay on the primary Python alone (Ruslan, 0.6.2).

## Acceptance Test

`tests/unit/test_a_release_records_a_contract_state.py` passes with 0.7.1 as the newest row and derives `patch`, apart
from the tag clauses, which wait for `v0.7.1` (container).

## Outcome (round 220, 2026-12-14)

**Gap measured.** On `17ddc049`: newest versioned row `0.7.0`, 1567, `breaking`; no Unreleased row, so the tree's
state is 0.7.0's; `test_a_release_records_a_contract_state.py` 48 passed. main's push cells: `test (3.11)` red on
`59e80833`, `b3e95b03`, `17ddc049` (UX-2181), the scheduled Timing red on `59e80833` and `3098c5c0` (UX-2182), one
TLS EOF each on `17ddc049` 3.12 and `b3e95b03` 3.11 (UX-2183), one J4 spawn overshoot on `17ddc049` 3.14 (UX-2184).

**Close measured.** `CHANGELOG.md`: a `0.7.1` row, `patch`, 2026-12-14, closed rows 1610; `0.7.0` frozen with digest
`e2ed60915db6`; body from `bga release-notes --from 1567 --to 1610`; `bga/__init__.py`, `pyproject.toml` and
`test_a_shadowed_checkout_warns_at_startup.py` at `0.7.1`.

review: review 50 at marker 1600. walk: seed 9, 2026-12-14, no new filing; `UX-1998`..`UX-2001` still ship open, named
in the head. The `TestEveryVersionedReleaseIsTagged` clauses red until `v0.7.1` is tagged on this commit (Ruslan's,
release guide step 8), and only once main's push run is green on all four Pythons.

Mutation: none - the cut writes no guard; `test_the_increment_matches_the_kind` already reddens on a wrong kind.
