# UX-2853: a page fold prints raw microseconds, and one table is forty rows open

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_fold_label_reads_as_its_cell.py`

## Motivation

On run N: 300 generated C++ elements, 4 builders x 4 jobs on 4 cores, cold, the page's fold labels read "Building ·
From (after the run's start) 20010424 · 2 levels, 4 rows": the row's start in microseconds, where the cell beside it
prints a time. The same `overcommitted_intervals` section is 4,422 px tall at 1440, 40 rows, and its folds fill the
side rail.

## Decomposition

surfaces: the fold's label builder and the interval table in `bga/viewer/`
inputs: a duration, a count and a name as the label's column; 3 and 40 rows
journey: reading the page
gap: a label goes round the column's own formatter

## Required Fix

The label uses the column's `quantity`, as the cell does, and the table opens at the page's ordinary row bound.

## Out of Scope

The rail's design.

## Acceptance Test

No rendered fold label holds a bare number of seven digits or more on a run with overcommitted intervals; removing the
formatter reddens it.

## Outcome (round 264, 2026-12-23)

A fold's label takes its row's measure as the cell prints it; two rows inside one rounded minute part at a tenth of a
second. A row holding a fold counts as three plain rows, so a table of them opens whole to 26 rows and at 25 past
that. An offset is no longer what a table is ranked by, so the bound keeps the longest windows and not the latest.

`python3 -m bga.cli view RUN --export page.html` on run N, read at 1440x900 with Playwright:

| | before | after |
|---|---|---|
| first label | `Building · From (after the run's start) 20010424` | `Building · From (after the run's start) 30.0 s` |
| labels and rail links with 7 or more digits | 8 shown of the first 8 | `"bad": []` |
| rows open, section height | 40, 4,422 px | 25, 2,506 px |

`python3 -m pytest -q -n0 tests/unit/test_a_fold_label_reads_as_its_cell.py` prints `7 passed`; under each mutation:

| mutation | output |
|---|---|
| the raw value goes into the label | 4 failed, 3 passed |
| two rows in one rounded minute share a label | 1 failed, 6 passed |
| a row with folds counts as one | 3 failed, 4 passed |
| the bound ranks by the offset | 1 failed, 6 passed |

Deviation: 40 rows were inside the page's ordinary bound of 80, so the bound itself had to learn that these rows are
87 to 110 px tall.
