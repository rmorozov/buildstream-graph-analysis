# UX-4651: every row of the page is built by hand

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4650 | **Found by:** the plan of the new report page, 2026-12-31, chosen by the owner | **Serves:** R1, R3 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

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

## Outcome (round 379, 2026-12-31) — 🟢 Done

**Premise:** held — the part files built eight folds by hand, and a finding, a fix and an element had each a mark and a bar of its own.

### The gap, measured

```text
folds built by hand in part files (test_every_row_is_one_kind.py, _BY_HAND)
part_compare 2 · part_elements 0 · part_first 3 · part_machine 0 · part_time 2 · part_trust 1
```

### After

```text
$ wc -l bga/viewer/{rows,cells,structured}.js
 132 rows.js   136 cells.js   1374 structured.js (1,499 before)
```

`rows.js` publishes `row`, `rowMenu`, `barRow`, `barList`, `fixRow`, `views`, `track`, `key`, `note`, `copyText`; `findings.js` `alsoFound`; `structured.js` `listTable`. A body made on opening is also made when the page is idle and before paper, since the browser's own search and print read what nobody opened. The table above falls as each part is drawn in these shapes.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| A1 | `part_machine.js` builds a `<details>` | `test_no_part_adds_a_fold_of_its_own` |
| A2 | the bodies are not made before paper | `test_a_row_opens_once_and_its_shapes_say_what_they_were_given`, both widths |
| A3 | a body is made on every opening | the same, both widths |
| A4 | a copy the browser refuses reads *Copied* | `test_a_saved_report_hands_over_what_it_holds` |
| A5 | the text to copy by hand is added at every press | the same |

### Deviation from the Required Fix

None.
