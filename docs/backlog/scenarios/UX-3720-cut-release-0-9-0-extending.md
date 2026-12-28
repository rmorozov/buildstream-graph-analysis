# UX-3720: cut release 0.9.0, extending

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the release list Ruslan asked for on 2026-12-25 | **Serves:** R8 | **Topic:** contracts | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** test_a_release_records_a_contract_state.py

## Motivation

The newest release is 0.8.0 (2026-12-16, closed-row marker 1622, tag `v0.8.0` on `c0865c08a`). Main at `aa8cbf58f` holds 1548 commits
since. `derive(0.8.0, tree)` reads `extending`: five contracts, five commands and 29 flags added, none bumped or removed. Gates:

- **Review**: review 69 carries marker 2006, at or after 1622.
- **Walk**: [`walk-seed-12.md`](../../audits/walk-seed-12.md), 2026-12-25, at or after the candidate (`b8e3ed9d3`, `bga/cli.py`).

## Required Fix

Release guide §"Cutting one": a 0.9.0 row, `extending`; 0.8.0 frozen with its digest; the closed rows folded and the body from
`bga release-notes`; the version in `bga/__init__.py` and `pyproject.toml`. The tag `v0.9.0` is Ruslan's.

## Out of Scope

The rows that go into 0.9.0 are their own.

## Acceptance Test

`tests/unit/test_a_release_records_a_contract_state.py` derives `extending` from 0.8.0 to 0.9.0 and passes, apart from
the tag clauses, which wait for `v0.9.0` (container).

## Outcome (round 320, 2026-12-25)

**Gap measured.** On `aa8cbf58f`, `_states()['0.8.0']` against `_tree_state()`: contracts 29 → 34, commands 35 → 40, flags 145 → 174, none gone;
`derive` = `extending`. The Unreleased section said "two contracts added" and "three commands": five of each had landed.

**Close measured.** `CHANGELOG.md`: a `0.9.0` row, `extending`, 2026-12-25, closed rows 2017; `0.8.0` frozen with digest `b3146fed0d3e`; the closed rows
folded into `closed/0015.md`; body from `bga release-notes --from 1622 --to 2017`; `bga/__init__.py`, `pyproject.toml` and
`test_a_shadowed_checkout_warns_at_startup.py` at `0.9.0`. The head is new and short, the upgrade note a list of what a script or a gate must check, and
the Unreleased paragraphs stand unchanged under "In detail".

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_a_release_records_a_contract_state.py   (on 7b52d852f, before the tag)
FAILED tests/unit/test_a_release_records_a_contract_state.py::TestEveryVersionedReleaseIsTagged::test_every_versioned_release_has_its_tag
FAILED tests/unit/test_a_release_records_a_contract_state.py::TestEveryVersionedReleaseIsTagged::test_every_tag_names_the_commit_that_set_its_version
FAILED tests/unit/test_a_release_records_a_contract_state.py::TestEveryVersionedReleaseIsTagged::test_every_release_tag_is_reachable_from_here
======================== 3 failed, 48 passed in 19.16s =========================
```

The three wait for the tag; the other clauses, the derivation, the frozen digest, the review and the walk among them, pass.

review: review 69 at marker 2006. walk: seed 12, 2026-12-25, `UX-3721`..`UX-3724` filed and named in the head. The
`TestEveryVersionedReleaseIsTagged` clauses red until `v0.9.0` is tagged on this commit (Ruslan's).

Mutation: none new - the guard derives the row from the two states.
