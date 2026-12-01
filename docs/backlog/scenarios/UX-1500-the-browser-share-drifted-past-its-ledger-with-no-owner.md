# UX-1500: the browser share drifted to 61.9% under fresh CI records, past its 60.4% ledger, with no open row owning the cut

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** #362's CI, `bst-tests (ubuntu-26.04)` on `fe8589c1` (2026-12-01) | **Serves:** the suite's wall on every pull request | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_suite_holds_its_shape_budget.py`

## Motivation

`test_the_browser_row_holds_the_ledger` went red on #362: "browser share
61.9% moved past the ledger's 60.4% (+1 point tolerance)". With records
`960125f2` fetched (`tools/dev_records.py fetch`), `dev_shape_budget.py`
reads the same 61.9% on main `45cd0b58` (browser 154 files, 2189.1 s of
3538.0 s), so the drift is in the browser tests' CI seconds, not in #362.
PR #362 adopted 61.9% to stay green; UX-1354, which owned the last cut, is
closed.

## Decomposition

Input classes: the 154 browser files ranked by their CI seconds in records
`960125f2` against the records the 60.4% was adopted from. Journey: none.

## Required Fix

Name the browser files whose CI seconds grew, and either cut them back or
move their checks to the DOM shim (`UX-1354`'s route), in `tests/` only.

## Out of Scope

The 40% target the shape budget states.

## Acceptance Test

`dev_shape_budget.py` reads at or under 60.4% on fresh records, and the
ledger is adopted back down.
