# UX-2659: a directory a test makes in its clone reads as an untracked path it rests on

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward, main's CI at `7fcf16725`, bst-tests (ubuntu-24.04), 2026-12-23 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_guard_reads_only_what_a_clone_has.py`

## Motivation

Main went red after #456: two of lane U's tests make an empty `examples/20-forced-width/files/toolchain` in a clone, and
the guard took the literal for a read. It reds only where that path is staged, which is main's bst job and no pull request.

## Decomposition

surfaces: `tests/unit/test_a_guard_reads_only_what_a_clone_has.py`
input classes: a line that makes the directory, a line that reads it
journey: none
guards: a made directory is no citation; the same path read on another line still is

## Required Fix

A line that calls `.mkdir(` names a path it writes, as a line with `tmp_path` does.

## Out of Scope

Running the whole suite with the toolchain staged on every pull request.

## Acceptance Test

With `examples/20-forced-width/files/toolchain` staged the guard is green, and a read of that path is still reported.

## Outcome (round 247, 2026-12-23)

**Premise:** held.

```text
$ mkdir -p examples/20-forced-width/files/toolchain/x
$ python3 -m pytest -q -p no:cacheprovider tests/unit/test_a_guard_reads_only_what_a_clone_has.py
before: 1 failed, 25 passed, 3 skipped     after: 28 passed, 2 skipped
```

| # | mutation | reddened |
|---|---|---|
| M1 | `\.mkdir\(` taken out of `WRITTEN_NOT_READ` | 2 of 28 |

Deviation: none.
