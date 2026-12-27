# UX-4101: the red ledger has recorded no red file since it was written

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 342, reading it for `UX-3750`, 2026-12-27 | **Serves:** whoever prices a guard | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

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
