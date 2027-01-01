# UX-4680: cut release 0.12.0, extending

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the owner, 2027-01-01 | **Serves:** R8 | **Topic:** contracts | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** test_a_release_records_a_contract_state.py

## Motivation

The newest release is 0.11.0 (2026-12-30, closed-row marker 2275). `derive(0.11.0, tree)` reads `extending`: one flag added, none removed, no contract moved. Gates:

- **Review**: review 79 carries marker 2376, at or after 2275.
- **Walk**: [`walk-seed-15.md`](../../audits/walk-seed-15.md), 2027-01-01, with the part that moved after it repeated the same day.

## Required Fix

Release guide §"Cutting one": a 0.12.0 row, `extending`; 0.11.0 frozen with its digest; the closed rows folded and the body from
`bga release-notes`; the version in `bga/__init__.py` and `pyproject.toml`. The tag `v0.12.0` is the owner's.

## Out of Scope

The rows that go into 0.12.0 are their own.

## Acceptance Test

`tests/unit/test_a_release_records_a_contract_state.py` derives `extending` from 0.11.0 to 0.12.0 and passes, apart from
the tag clauses, which wait for `v0.12.0` (container).

## Outcome (round 383, 2027-01-01)

**Gap measured.** `_states()['0.11.0']` against `_tree_state()`: contracts 35 → 35, commands 42 → 42, flags 180 → 181 (`whatif/--left`), none gone; `derive` = `extending`.

**Close measured.** `CHANGELOG.md`: a `0.12.0` row, `extending`, 2027-01-01, closed rows 2380; `0.11.0` frozen with digest `497586c2ca06`; the closed rows
folded into `closed/0018.md`; body from `bga release-notes --from 2275 --to 2380`; `bga/__init__.py`, `pyproject.toml` and
`test_a_shadowed_checkout_warns_at_startup.py` at `0.12.0`. The head is new and short; the Unreleased entries stand under "In detail".

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_a_release_records_a_contract_state.py   (on this commit, before the tag)
FAILED tests/unit/test_a_release_records_a_contract_state.py::TestEveryVersionedReleaseIsTagged::test_every_versioned_release_has_its_tag
FAILED tests/unit/test_a_release_records_a_contract_state.py::TestEveryVersionedReleaseIsTagged::test_every_tag_names_the_commit_that_set_its_version
FAILED tests/unit/test_a_release_records_a_contract_state.py::TestEveryVersionedReleaseIsTagged::test_every_release_tag_is_reachable_from_here
======================== 3 failed, 48 passed in 20.99s =========================
```

The three wait for the tag; the other clauses, the derivation, the frozen digest, the review and the walk among them, pass.

review: review 79 at marker 2376. walk: seed 15, 2027-01-01, `UX-4682` and `UX-4683` fixed, `UX-4684`..`UX-4686` named in the head.

Mutation: none new - the guard derives the row from the two states.
