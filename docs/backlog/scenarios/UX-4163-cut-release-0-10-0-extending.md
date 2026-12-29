# UX-4163: cut release 0.10.0, extending

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the pilot batch Ruslan asked for on 2026-12-28 | **Serves:** R8 | **Topic:** contracts | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** test_a_release_records_a_contract_state.py

## Motivation

The newest release is 0.9.0 (2026-12-25, closed-row marker 2017). `derive(0.9.0, tree)` reads `extending`: one contract, one command and five flags added,
none bumped or removed. Gates:

- **Review**: review 74 carries marker 2250, at or after 2017.
- **Walk**: [`walk-seed-13.md`](../../audits/walk-seed-13.md), 2026-12-28, with the part that moved after it repeated the same day.

## Required Fix

Release guide §"Cutting one": a 0.10.0 row, `extending`; 0.9.0 frozen with its digest; the closed rows folded and the body from
`bga release-notes`; the version in `bga/__init__.py` and `pyproject.toml`. The tag `v0.10.0` is Ruslan's.

## Out of Scope

The rows that go into 0.10.0 are their own.

## Acceptance Test

`tests/unit/test_a_release_records_a_contract_state.py` derives `extending` from 0.9.0 to 0.10.0 and passes, apart from
the tag clauses, which wait for `v0.10.0` (container).

## Outcome (round 345, 2026-12-29)

**Gap measured.** On `f5a3a115e`, `_states()['0.9.0']` against `_tree_state()`: contracts 34 → 35, commands 40 → 41, flags 174 → 179, none gone; `derive` = `extending`.

**Close measured.** `CHANGELOG.md`: a `0.10.0` row, `extending`, 2026-12-29, closed rows 2251; `0.9.0` frozen with digest `f63585d04a0c`; the closed rows
folded into `closed/0016.md`; body from `bga release-notes --from 2017 --to 2251`; `bga/__init__.py`, `pyproject.toml` and
`test_a_shadowed_checkout_warns_at_startup.py` at `0.10.0`. The head is new and short; the Unreleased paragraphs stand unchanged under "In detail".

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_a_release_records_a_contract_state.py   (on this commit, before the tag)
FAILED tests/unit/test_a_release_records_a_contract_state.py::TestEveryVersionedReleaseIsTagged::test_every_versioned_release_has_its_tag
FAILED tests/unit/test_a_release_records_a_contract_state.py::TestEveryVersionedReleaseIsTagged::test_every_tag_names_the_commit_that_set_its_version
FAILED tests/unit/test_a_release_records_a_contract_state.py::TestEveryVersionedReleaseIsTagged::test_every_release_tag_is_reachable_from_here
======================== 3 failed, 48 passed in 27.85s =========================
```

The three wait for the tag; the other clauses, the derivation, the frozen digest, the review and the walk among them, pass.

review: review 74 at marker 2250. walk: seed 13, 2026-12-28, `UX-4160` fixed, `UX-4161` and `UX-4162` named in the head.

Mutation: none new - the guard derives the row from the two states.
