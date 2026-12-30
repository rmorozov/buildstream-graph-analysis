# UX-4340: cut release 0.11.0, extending

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the batch of 2026-12-29 evening | **Serves:** R8 | **Topic:** contracts | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** test_a_release_records_a_contract_state.py

## Motivation

The newest release is 0.10.0 (2026-12-29, closed-row marker 2251). `derive(0.10.0, tree)` reads `extending`: one command and one flag added, none removed, no contract moved. Gates:

- **Review**: review 75 carries marker 2273, at or after 2251.
- **Walk**: [`walk-seed-14.md`](../../audits/walk-seed-14.md), 2026-12-30, with the part that moved after it repeated the same day.

## Required Fix

Release guide §"Cutting one": a 0.11.0 row, `extending`; 0.10.0 frozen with its digest; the closed rows folded and the body from
`bga release-notes`; the version in `bga/__init__.py` and `pyproject.toml`. The tag `v0.11.0` is the owner's.

## Out of Scope

The rows that go into 0.11.0 are their own.

## Acceptance Test

`tests/unit/test_a_release_records_a_contract_state.py` derives `extending` from 0.10.0 to 0.11.0 and passes, apart from
the tag clauses, which wait for `v0.11.0` (container).

## Outcome (round 354, 2026-12-30)

**Gap measured.** On `9f097c90c`, `_states()['0.10.0']` against `_tree_state()`: contracts 35 → 35, commands 41 → 42, flags 179 → 180, none gone; `derive` = `extending`.

**Close measured.** `CHANGELOG.md`: a `0.11.0` row, `extending`, 2026-12-30, closed rows 2275; `0.10.0` frozen with digest `22d531db3529`; the closed rows
folded into `closed/0017.md`; body from `bga release-notes --from 2251 --to 2275`; `bga/__init__.py`, `pyproject.toml` and
`test_a_shadowed_checkout_warns_at_startup.py` at `0.11.0`. The head is new and short; the Unreleased entries stand unchanged under "In detail".

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_a_release_records_a_contract_state.py   (on this commit, before the tag)
FAILED tests/unit/test_a_release_records_a_contract_state.py::TestEveryVersionedReleaseIsTagged::test_every_versioned_release_has_its_tag
FAILED tests/unit/test_a_release_records_a_contract_state.py::TestEveryVersionedReleaseIsTagged::test_every_tag_names_the_commit_that_set_its_version
FAILED tests/unit/test_a_release_records_a_contract_state.py::TestEveryVersionedReleaseIsTagged::test_every_release_tag_is_reachable_from_here
======================== 3 failed, 48 passed in 20.10s =========================
```

The three wait for the tag; the other clauses, the derivation, the frozen digest, the review and the walk among them, pass.

review: review 75 at marker 2273. walk: seed 14, 2026-12-30, `UX-4341` fixed, `UX-4342`..`UX-4344` named in the head.

Mutation: none new - the guard derives the row from the two states.
