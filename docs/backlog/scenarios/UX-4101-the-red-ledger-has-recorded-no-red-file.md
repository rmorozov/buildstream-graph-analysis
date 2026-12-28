# UX-4101: the red ledger has recorded no red file since it was written

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 342, reading it for `UX-3750`, 2026-12-27 | **Serves:** whoever prices a guard | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_red_ledger_is_appended_on_push.py`

**Raises:** `tools/dev_red_ledger.py`

## Motivation

`tools/dev_red_ledger.py --from-pr` runs on each push to main and keeps the test files that went red on the merged pull request, for `dev_guard_prices` to read as each guard's last catch. It asks for the runs of
the pull request's **last** head, and nothing merges red (`UX-995`), so that head's run is always green:

```text
job red-ledger-adopt on 0d14e8ad7      0 red file(s) recorded for 0d14e8ad
tests/red_ledger.json on `records`     no such file
PR 574, PR 573                         each had a red ci.yml run on an earlier head (f20ab44fd, 8e7b79e81)
```

So every guard reads as one that never caught anything.

## Decomposition

surfaces: `tools/dev_red_ledger.py`
inputs: a pull request red on an earlier head, on two, on none; a cancelled run; a run whose artifacts expired
track: judgement: how far back, and a head that a catch-up merged

## Required Fix

The red runs of each head the pull request had are read, and a file is recorded once for a pull request.

## Out of Scope

Reds on main itself, which `UX-3750` names in the run.

## Acceptance Test

Given a pull request whose first head is red in one file and whose last is green, that file is recorded. Mutation: only the last head is read.

## Outcome (round 346, 2026-12-28) — 🟢 Done

**Premise:** held.

The red and the cancelled runs of every head are read: the pull request's commits, which hold those of one it was stacked on, and what its branch, in its own repository, ran from its opening to its merge, which a forced push may have taken away.
A test that was red and then green when the same run was run again is no catch (`UX-4181`).

### After

`Runs.red` on GitHub, for two merges that recorded nothing:

```text
590095d8a  PR 574  52030404544 (f20ab44fd, red), and 3 cancelled
67373d02e  PR 584  52168613244 and 52163506245, red on the heads of 581 and 582, which it landed; and 3 cancelled
acd1462e9  PR 585  none: documents alone
```

A session cannot download an artifact, so which files they name is read by CI, from the first push on.

### Mutations verified red and reverted (8)

| # | mutation | reddened |
|---|---|---|
| L1 | only the last head | 4 failed, 11 passed |
| L2 | a cancelled run is not read | 3 failed, 12 passed |
| L3 | the branch before a forced push is not read | 2 failed, 13 passed |
| L4 | the first page of a listing alone | 1 failed, 14 passed |
| L5 | the branch's runs before the pull request | 1 failed, 14 passed |
| L6 | an expired artifact | 1 failed, 14 passed |
| L7 | a fork's branch of the same name | 1 failed, 14 passed |
| L8 | the branch's runs after the merge | 1 failed, 14 passed |

L7 and L8 are the outside review's findings on PR 587: a branch's name is not one across forks, and a branch is used again after its merge. L1 passed at first: the cell's runs were all of the pull request's own branch. They are of another now.

The merges before this one are not read again: their entries stay missing. `new-tests` keeps no report, so a red there alone is no catch.
