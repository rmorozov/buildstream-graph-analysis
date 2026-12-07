# UX-1500: the browser share drifted to 61.9% under fresh CI records, past its 60.4% ledger, with no open row owning the cut

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** #362's CI, `bst-tests (ubuntu-26.04)` on `fe8589c1` (2026-12-01) | **Serves:** the suite's wall on every pull request | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_suite_holds_its_shape_budget.py::test_the_browser_row_holds_the_ledger`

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

## Outcome (round 199, 2026-12-05) — 🟢 Done

**Premise:** falsified in part — the browser seconds did grow, but the share fell back on its own when the
unit class grew.

### The gap, measured

```text
$ python3 <reads dev_shape_budget over records' tests/ci_reference.json at three commits>
records    when               share  browser  total
9469b026   2026-10-11 16:53   60.4%   1909s  3164s   (the 60.4% adopt)
6ec10831   2026-12-01 19:21   61.9%   2189s  3538s
9540cd86   2026-12-05 07:15   45.0%   2104s  4675s
grown most, 9469b026 -> 6ec10831 -> 9540cd86 (s):
test_filter_and_back_state_is_kept_and_told.py   40.1  94.4  50.1
test_a_key_column_matches_exactly.py             22.3  68.3  22.8
test_the_narrow_page_keeps_its_place.py         141.4 182.8 188.9
test_an_element_view_answers_whole.py            52.0  74.8  45.3
test_a_wait_quantity_has_one_name.py             42.2  63.9  68.5
```

Browser seconds rose 10% since the adopt; the two files that grew most at 61.9% fell back without a change,
so they were runner noise. The jobserver rounds added ~1,000 s of unit tests, and the share dropped to 45%.

### After

```text
$ python3 tools/dev_shape_budget.py | tail -2 | head -1      # records 425771a1
browser budget: 45.0% measured, 40% the Required Fix states, 48.9% the ledger holds
share over the six records since the unit growth (12-04 09:12 .. 12-05 07:15): 48.9 48.6 47.2 47.5 44.9 45.0
```

The ledger holds 48.9%, the highest of the six, not `--adopt`'s 45.0%: one day moved it 2.6 points, and the
+1 tolerance on 45.0 would red main on the 12-04 readings.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | ledger at 43.9% (measured 45.0 past +1) | `test_the_browser_row_holds_the_ledger`, 1 of 4 |

### Deviation from the Required Fix

No browser file is cut: the measured share is 15 points under the old ledger with none.
