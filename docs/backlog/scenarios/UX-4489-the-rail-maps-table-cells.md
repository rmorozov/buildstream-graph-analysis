# UX-4489: the rail lists "Building" eight times

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-4485 | **Found by:** the review of the new two-plane page, 2026-12-30, chosen by the owner | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_an_element_card_is_a_row.py`

## Motivation

With the machine chapter open the rail has 16 entries that read `Building · From (after the run's…` and two that read `+17 More`; under the elements it has six that read `Elements`. Each is a fold in a table's cell.

## Decomposition

surfaces: `subsections` in `bga/viewer/nav.js`
inputs: a fold of a section's own, a fold in a cell, both
track: mechanical

## Required Fix

In `bga/viewer/nav.js` the rail lists a section's own folds, and a table cell's only where its row has a name that tells it apart. A time is not a name.

## Out of Scope

The entries of the element table's views.

## Acceptance Test

`tests/unit/test_an_element_card_is_a_row.py`: no entry stands in a row that begins with a time, and no two in one table read alike. Mutation: list them again.

## Outcome (round 362, 2026-12-30) — 🟢 Done

| mutation | reddened |
|---|---|
| a fold in a row of a time listed | `test_the_rail_lists_a_cell_s_fold_only_by_its_row_s_name` |
| folds of one name listed | `test_two_folds_of_one_name_with_no_row_name_are_left_off_the_rail` |

The first form left out every fold in a cell. `test_jump_finds_what_the_rail_lists.py` reddened: "Level 3" was no longer to be found by Jump.

The acceptance test, on the pages of `tests/pages.py`:

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_an_element_card_is_a_row.py
13 passed in 4.57s
```

**Deviation from the Required Fix:** none.
