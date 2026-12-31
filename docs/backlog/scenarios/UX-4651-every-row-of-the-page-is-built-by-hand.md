# UX-4651: every row of the page is built by hand

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-4650 | **Found by:** the plan of the new report page, 2026-12-31, chosen by the owner | **Serves:** R1, R3 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_every_row_is_one_kind.py`

## Motivation

A question, a finding, a fix and an element are each a fold of their own make, with their own mark, bar and buttons. A reader learns four kinds of row, and each redesign draws all four again.

## Decomposition

surfaces: `bga/viewer/rows.js`, `bga/viewer/cells.js` (new), `alsoFound` in `findings.js`, `listTable` in `structured.js`, `ASSETS` in `tools/bga_view.py`
inputs: a row with a body that is a node, a list, a function; a graded row and a plain one; a list under and over its bound; a table of 10 rows and of 11
track: judgement

## Required Fix

One module publishes the shapes the parts are drawn in: a question's row, its menu, a bar, a list of bars, a fix, a choice of views, a key and a note. A part builds no fold of its own; the ones that still do are counted, and the count only falls.

## Out of Scope

Drawing the parts in these shapes (`UX-4654` on).

## Acceptance Test

`tests/unit/test_every_row_is_one_kind.py`. Mutation: a part builds its own `<details>`.
