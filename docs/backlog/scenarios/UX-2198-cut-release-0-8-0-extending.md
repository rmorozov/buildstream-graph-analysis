# UX-2198: cut release 0.8.0, extending

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2197 | **Found by:** Ruslan, "let's also prepare 0.8.0 cut as well" (2026-12-16) | **Serves:** R8 | **Topic:** contracts | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** test_a_release_records_a_contract_state.py

## Motivation

The newest release is 0.7.2 (2026-12-15, closed-row marker 1615, tag `v0.7.2` on `b0641c456`). #423 then landed the
BuildStream runtime patch: `bga capture run --bst-patch jobserver` (and, hidden, `snapshot`). No contract id or command
moved; the flag set did (`UX-2197`), so the kind is `extending` and the version 0.8.0. Gates:

- **Review**: review 52 carries marker 1620, at or after 1615.
- **Walk**: [`walk-seed-11.md`](../../audits/walk-seed-11.md), 2026-12-16, after the candidate (#423's `bga/cli.py`).

## Required Fix

Release guide §"Cutting one": a 0.8.0 row, `extending`; 0.7.2 frozen with its digest; the body from
`bga release-notes`; the version in `bga/__init__.py` and `pyproject.toml`. The tag `v0.8.0` is Ruslan's.

## Out of Scope

The rows that go into 0.8.0 are their own; the walk's `UX-2199`..`UX-2201` ship open and named in the head.

## Acceptance Test

`tests/unit/test_a_release_records_a_contract_state.py` derives `extending` from 0.7.2 to 0.8.0 and passes, apart from
the tag clauses, which wait for `v0.8.0` (container).

## Outcome (round 223, 2026-12-16)

**Gap measured.** On `633e96b1d`: newest versioned row `0.7.2`, 1615, `patch`, its 144 flags as at `b0641c456`; the tree's
flag set adds `capture/run/--bst-patch` and removes none; `ids()` 29, commands unmoved; `derive(0.7.2, tree)` =
`extending`.

**Close measured.** `CHANGELOG.md`: a `0.8.0` row, `extending`, 2026-12-16, closed rows 1622; `0.7.2` frozen with digest
`3a5395ffeeeb` (flags included, `UX-2197`); body from `bga release-notes --from 1615 --to 1622`; `bga/__init__.py`,
`pyproject.toml` and `test_a_shadowed_checkout_warns_at_startup.py` at `0.8.0`.

review: review 52 at marker 1620. walk: seed 11, 2026-12-16, `UX-2199`..`UX-2201` filed and named in the head. The
`TestEveryVersionedReleaseIsTagged` clauses red until `v0.8.0` is tagged on this commit (Ruslan's).

Mutation: none new - `UX-2197`'s `test_a_new_flag_is_extending` is the clause this row's kind rests on.
