# UX-4621: a card starts with figures and not with what is wrong

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4620 | **Found by:** the fifth review of the two-plane page, 2026-12-31, chosen by the owner | **Serves:** R1, R3 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_an_element_opens_inside_its_table.py`

## Motivation

An open card lists up to forty figures in one block before the reader meets its advice in full. The advice is in the order it was published, not by how grave it is.

## Decomposition

surfaces: `elementSection` and `KEY_FIGURES` in `bga/viewer/element.js`, `bga/viewer/style.css`
inputs: a card with advice of three grades, with none, of Plane 1 alone; 390 px
track: mechanical

## Required Fix

In `bga/viewer/element.js` a card is its advice, gravest first, then up to six figures, its buttons, and folds for the rest.

## Out of Scope

The advice itself, which the analyzer writes.

## Acceptance Test

`tests/unit/test_an_element_opens_inside_its_table.py`: the parts of an open card stand in that order, with three to six figures. Mutation: the figures before the advice.

## Outcome (round 371, 2026-12-31) — 🟢 Done

An open card's first screen, the element with the most figures on `fdsdk@798668ba`.
The builds, the export and the command are those of `UX-4620`, whose `card_figures` counts them all and
`card_figures_seen` those before any fold (macro: 13 of 36 before, 6 of 35 after):

```text
                       before                      after
first                  its buttons                 its advice, high before medium
then                   16 figures of its 39        6 figures, then its buttons
last                   its advice, 4 lines         32 more figures and the rest, in folds
```

The acceptance test is `python3 -m pytest -q tests/unit/test_an_element_opens_inside_its_table.py`: 19 passed in 6.69 s.

| mutation | reddened |
|---|---|
| the figures before the advice | `test_an_element_opens_inside_its_table.py`, the order of a card |
| every figure a key figure | the same |

**Deviation from the Required Fix:** none.
