# UX-2224: the small-file picker skips a bst-gated file

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** CI `bst-tests (ubuntu-24.04)` on PR #423 head 4e548ec73, 2026-12-15 | **Serves:** R5 | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_slow_file_says_which_file.py`

## Motivation

`_a_small_file` picks the first unlisted unit file that CI's record calls small. The record comes from `test`, which
has no `bst`, so `test_a_bare_log_keeps_its_junctioned_target.py` (UX-2186) reads 0.06 s there; `bst-tests` has `bst`,
runs its `bst show` case, and the confirm re-run measures it 2.0 s alone: `test_the_same_report_confirmed_clears_it`
reds (`assert 1 == 0`). Latent on main since the record gained the file.

## Required Fix

The picker skips a file gated on `which("bst")`.

## Out of Scope

Recording per-job durations.

## Acceptance Test

With `bst` on PATH, `test_the_same_report_confirmed_clears_it` passes (container).

## Outcome

**Gap:** with `bst` on PATH (`/tmp/claude-0/bstonly/bst`, pip 2.8.2), `PYTEST_XDIST= pytest tests/unit/test_a_slow_file_says_which_file.py::TestItFailsNamingTheFile::test_the_same_report_confirmed_clears_it`:
`1 failed`, `test_a_bare_log_keeps_its_junctioned_target.py  4.5s  listed small, measured medium (alone, single process)`.
CI read the same on `bst-tests (ubuntu-24.04)` at 2.0 s.

**Close:** the picker skips a file whose text names `which("bst")`. The whole file: 155 passed with `bst` on PATH,
155 passed without.

| mutation | result |
|---|---|
| drop `not gated` from the picker's condition | red with `bst` on PATH: `1 failed`, the bare-log file named |

**Deviation:** none.
