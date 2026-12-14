# UX-2004: cut release 0.7.0, breaking

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan, "yes, let's issue new release" (2026-12-07) | **Serves:** R8 | **Topic:** contracts | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** test_a_release_records_a_contract_state.py

## Motivation

The newest release is 0.6.3 (2026-11-27, closed-row marker 1333). Since then `plane2/v4` replaced `plane2/v3` as the
written contract and `bga jobserver` joined the commands, so the Unreleased row derives `breaking`, which moves MINOR.
Cut from main, not waiting on the CodSpeed x64 reading or further backlog rows (Ruslan, 2026-12-07). Gates:

- **Review**: review 48 carries marker 1545, at or after 1333.
- **Walk**: [`walk-seed-8.md`](../../audits/walk-seed-8.md), 2026-12-07, on the candidate `74211953` itself.

## Required Fix

Release guide §"Cutting one": Unreleased becomes a 0.7.0 row, `breaking`; 0.6.3 frozen with its digest; the body from
`bga release-notes`; the version in `bga/__init__.py` and `pyproject.toml`. The head says the jobserver is pilot-ready
and off by default, with no savings figure yet. The tag `v0.7.0` is Ruslan's.

## Out of Scope

The rows that go into 0.7.0 are their own; the walk's filings ship open, named in the head.

## Acceptance Test

`tests/unit/test_a_release_records_a_contract_state.py` passes with 0.7.0 as the newest row and derives `breaking`, apart
from the tag clauses, which wait for `v0.7.0`.

## Outcome (round 211, 2026-12-07)

**Gap measured.** On `74211953`: newest versioned row `0.6.3`, 1333, `patch`; the Unreleased row derives `breaking`
(`plane2/v4`, `jobserver`); `test_a_release_records_a_contract_state.py` 48 passed.

**Close measured.** `CHANGELOG.md`: a `0.7.0` row, `breaking`, 2026-12-07, closed rows 1567; `0.6.3` frozen with digest
`482ae001b0f6`; body from `bga release-notes --from 1333 --to 1567`; `bga/__init__.py`, `pyproject.toml` and
`test_a_shadowed_checkout_warns_at_startup.py` at `0.7.0`.

review: review 48 at marker 1545. walk: seed 8, 2026-12-07, on the candidate; its `UX-1998`..`UX-2001` ship open, named
in the head. Main's cells: `UX-1997` closed in this round; `UX-1996`, `UX-2002` and `UX-2003` are the load and
residue flakes still open, each with its row. The `TestEveryVersionedReleaseIsTagged` clauses red until `v0.7.0` is
tagged on this commit (Ruslan's, release guide step 8).

Mutation: none - the cut writes no guard; `test_the_increment_matches_the_kind` already reddens on a wrong kind.
