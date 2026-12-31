# UX-4620: each element stands twice, in a table and in a list of cards

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4486 | **Found by:** the fifth review of the two-plane page, 2026-12-31, chosen by the owner | **Serves:** R1, R3 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_an_element_opens_inside_its_table.py`
**Raises:** `tools/bga_view.py` - the budget's comment gains the line that says why it moved.

## Motivation

The element chapter holds a table of elements and, under it, a row for each of the same elements that opens as its card. A reader looks for one name in two lists. The table's nine columns say nothing of what stands out, and at 390 px a duration is cut.

## Decomposition

surfaces: `seatCards` in `bga/viewer/element.js`, `elementStandsOut` in `bga/viewer/pairs.js`, `bga/viewer/tables.js`, `bga/viewer/structured.js`, `bga/viewer/app.js`, `bga/viewer/style.css`, `_ELEMENT_PRESETS` in `bga/schemas.py`, styleguide §3q
inputs: a press, a link, Back, Expand all, Focus; a sort, a page, a filter and another view with a card open; an element with no advice, off the path, or of no duration; paper; 390 px
track: mechanical

## Required Fix

In `bga/viewer/element.js` a card opens in a row of the element table under its element's row, and is drawn nowhere while it is shut. `bga/viewer/pairs.js` gives the main view a column that says what stands out.

## Out of Scope

What a card holds, and the other views of the table.

## Acceptance Test

`tests/unit/test_an_element_opens_inside_its_table.py`: a press on a name opens its card under its row and moves nothing, a sort keeps it there, a filter that drops the row does not lose it, and a link lands on the row. Mutation: the card stays on the chapter's shelf.

## Outcome (round 371, 2026-12-31) — 🟢 Done

131 elements built, a page of 1,200 px and one of 390; `before` is round 368's page:

```text
px                       before    after
landed, 1200              2,463    2,308
landed, 390               4,360    4,181
every chapter open, 1200  9,282    7,226
every chapter open, 390  14,921   12,139
paper, A4 pages              89       92
```

A long name ran into its time at 390 px in the first form. A press, a link, Back, Forward, Expand all, Focus, a sort, a page, a filter and another view were each tried with a card open. Four of them were wrong
at first and older guards said so: Forward left the card shut, Expand all left every card on the shelf, a closed card came back at another
place, and a card opened from a link stood under the table's own tools. The main view no longer draws an element's level or flags, and its
box still reads them: `unweighted_depth: = 12` and `is_leaf: yes` answer as they did.

| mutation | reddened |
|---|---|
| the card stays on the chapter's shelf | `test_an_element_opens_inside_its_table.py`, a press, a sort and a link |
| a shut card stands in sight | the same, the shut chapters |
| no card moves when its table is laid out again | the same, a sort |
| "Saves up to" says twice the saving | the same, what stands out |
| "off the critical path" said of any element | the same |
| Forward leaves a kept card shut | `test_the_narrow_rail_jump_box_keeps_the_place_read.py` |
| Expand all opens the folds and seats no card | `test_a_control_acts_on_what_it_names.py` |
| a phone's row keeps a long name on one line | the same guard file, a long name |
| the filter box reads drawn columns alone | `test_an_element_view_answers_whole.py` |

The doubled saving passed the guard's first form: it read a field this page's first actions do not carry. It now reads the path's own.

Limits: the page's own half of an export 193,000 to 203,000 bytes, 202,221 read, for all four tasks of the round.

**Deviation from the Required Fix:** where an element's row is not on the page a card stands after the table, with its own head.
