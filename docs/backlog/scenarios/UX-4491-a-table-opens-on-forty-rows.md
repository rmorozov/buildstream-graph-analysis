# UX-4491: a table opens on forty rows and its numbers are not drawn

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4490 | **Found by:** the second review of the new two-plane page, 2026-12-30, chosen by the owner | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Raises:** `tools/bga_view.py` - the budget's comment gains the line that says why it moved.
**Guard:** `tests/unit/test_a_page_says_each_thing_once.py`

## Motivation

A ranked table opens on 40 rows, and one of 80 or fewer opens whole. Row 11 is seldom the answer, and how far the first row stands from the rest is to be worked out from the digits.
The tools above a table take up to three lines.

## Decomposition

surfaces: `openingBound` and `drawBars` in `bga/viewer/tables.js`, `bga/viewer/structured.js`, `bga/viewer/drawings.js`, `bga/viewer/style.css`, styleguide §3o
inputs: 12 rows, 13, 80, 200, 239; a critical path; a sort on another column; a column with no numbers; a filter; paper; 390 px
track: mechanical

## Required Fix

In `bga/viewer/tables.js` a table opens on ten rows and draws the column it is sorted by, and in `bga/viewer/structured.js` one press shows the rest. The tools are one line.

## Out of Scope

The order of a table, what a filter reads, and the critical path's own bound.

## Acceptance Test

`tests/unit/test_a_page_says_each_thing_once.py`: a table of more than 12 rows opens on 10 and says how many more, one press shows them, and each bar is its figure against the largest. Mutation: bars against the largest of the whole page.

## Outcome (round 363, 2026-12-30) — 🟢 Done

A table of more than 12 rows opens on 10; before, one of 80 or fewer opened whole and a longer one on 25 or 40. The critical path keeps its own bound.

| mutation | reddened |
|---|---|
| opens on 25; "Show N more" counts every row; the press does nothing; the range strip where every row is shown | `test_a_table_opens_on_ten_rows_and_says_how_many_more` |
| 12 rows bounded | `test_two_rows_past_the_ten_are_not_worth_a_press` |
| bars against another largest; no bars | `test_a_bar_is_its_figure_against_the_largest` |
| the strip on a line of its own | `test_the_tools_above_a_table_are_one_line` |

The first run of the 12-row mutation passed: no table of the page has 11 or 12 rows. The bound is now asked on its own.

The acceptance test, on the pages of `tests/pages.py`:

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_a_page_says_each_thing_once.py
12 passed in 4.37s
```

**Deviation from the Required Fix:** the range strip stays where rows are held back. The page's byte budget moved, 182,000 -> 187,000.
