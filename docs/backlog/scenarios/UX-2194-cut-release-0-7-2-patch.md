# UX-2194: cut release 0.7.2, patch

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan, "let's issue new release 0.7.2" (2026-12-15) | **Serves:** R8 | **Topic:** contracts | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** test_a_release_records_a_contract_state.py

## Motivation

The newest release is 0.7.1 (2026-12-14, closed-row marker 1610). Since then round 221 closed the junctioned-target
rows (`UX-2186`..`UX-2189`). No contract id, command or flag moved: there is no Unreleased row, so the state is
0.7.1's and the kind is `patch`. `UX-2188` added an optional `namesakes` key to `blast/v2` and `whatif/v1`, which the
head must say (review 51). Gates:

- **Review**: review 51 carries marker 1614, at or after 1610.
- **Walk**: [`walk-seed-10.md`](../../audits/walk-seed-10.md), 2026-12-15, after the candidate `7d7f6b55` (2026-12-15).

## Required Fix

Release guide §"Cutting one": a 0.7.2 row, `patch`; 0.7.1 frozen with its digest; the body from `bga release-notes`;
the version in `bga/__init__.py` and `pyproject.toml`. The tag `v0.7.2` is Ruslan's.

## Out of Scope

The rows that go into 0.7.2 are their own; `UX-2193`, the walk's filing, ships open and named in the head.

## Acceptance Test

`tests/unit/test_a_release_records_a_contract_state.py` passes with 0.7.2 as the newest row and derives `patch`, apart
from the tag clauses, which wait for `v0.7.2` (container).

## Outcome (round 222, 2026-12-15)

**Gap measured.** On `78f1d598`: newest versioned row `0.7.1`, 1610, `patch`; no Unreleased row;
`test_a_release_records_a_contract_state.py` 48 passed; `git diff --stat v0.7.1..HEAD -- bga/schemas.py
bga/contracts.py`: `schemas.py` +3/-1 (`namesakes` optional on `blast/v2`, `whatif/v1`), `contracts.py` untouched;
`ids()` 29.

**Close measured.** `CHANGELOG.md`: a `0.7.2` row, `patch`, 2026-12-15, closed rows 1615; `0.7.1` frozen with digest
`e2ed60915db6`; body from `bga release-notes --from 1610 --to 1615`; `bga/__init__.py`, `pyproject.toml` and
`test_a_shadowed_checkout_warns_at_startup.py` at `0.7.2`.

review: review 51 at marker 1614. walk: seed 10, 2026-12-15, one filing, `UX-2193`, named in the head with
`UX-1998`..`UX-2001`. The `TestEveryVersionedReleaseIsTagged` clauses red until `v0.7.2` is tagged on this commit
(Ruslan's, release guide step 8).

Mutation: none - the cut writes no guard; `test_the_increment_matches_the_kind` already reddens on a wrong kind.
