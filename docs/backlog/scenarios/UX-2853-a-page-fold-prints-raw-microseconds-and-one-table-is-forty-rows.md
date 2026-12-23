# UX-2853: a page fold prints raw microseconds, and one table is forty rows open

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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
