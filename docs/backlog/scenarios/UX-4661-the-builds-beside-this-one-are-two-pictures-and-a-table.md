# UX-4661: the builds beside this one are two pictures and a table

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-4653 | **Found by:** the plan of the new report page, 2026-12-31, chosen by the owner | **Serves:** R1, R4 | **Topic:** viewer | **Area:** bga/viewer/part_compare.js | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_builds_beside_this_one_are_rows.py`

## Motivation

"What changed since last time?" is a table of every element of both builds, a strip whose sentence says "outside the noise band, inside the observed range", and a line over the last twelve builds that is read by hovering. On a build of 131 elements against one that had most of them cached, the table opens on ten of 131 rows and says nothing of which grew. A band wider than its middle starts at -56 min.

## Decomposition

surfaces: `partCompare.draw` in `bga/viewer/part_compare.js`; `barList`, `barRow` and `dots` in `bga/viewer/rows.js`; the `compare` chapter in `outline.js`; the direct calls in `app.js`; the band's and the trend's rules in `style.css`
inputs: no earlier build, a refused one, too few for a band; an element in one build only; a range under zero; a store row that is no row, a build that did not finish; a store over the window; a saved page
track: judgement

## Required Fix

Three rows, each saying its answer while it is shut. The elements that moved, in the order the comparison ranked them, as slower, faster and in one build only, with any element by name. The build's length against the usual range, as three lines on one scale. The builds of the project, newest first, each a link to its report. A list adds 60 lines a press, as a table does. The page sorts and subtracts nothing.

## Out of Scope

What was rebuilt for nothing (`UX-4662`), and the page for all builds (`UX-4663`).

## Acceptance Test

`tests/unit/test_the_builds_beside_this_one_are_rows.py`. Mutations: the page sorts the elements by their change; the range keeps its edge under zero.

## Outcome (round 379, 2026-12-31) — 🟢 Done

**Premise:** held — the shut chapter gave the name of a table, and the range of the build measured began at -56 min.

### The gap and the close, measured

`20261230T030915Z` of a project with 49 stored builds:

| | before | after |
|---|---|---|
| the shut chapter, of the two builds | the name of a table of 131 rows | the change, and how many slower, faster and only in one build |
| the usual range | -56 min to 1 h 45 min | 0 to 1 h 45 min |
| a press past the bound of a list | every row | 60 more |

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | the page sorts the elements by their change | `test_the_elements_keep_the_order_and_the_counts_of_the_comparison` |
| A2 | the range keeps its edge under zero | `test_a_range_that_reaches_under_nothing_starts_at_nothing` |

### Deviation from the Required Fix

None. The guard first passed under A2, since the sentence was right while the bar began left of its line; it now reads where the bars begin.
