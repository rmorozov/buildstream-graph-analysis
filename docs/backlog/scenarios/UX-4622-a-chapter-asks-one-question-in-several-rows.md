# UX-4622: a chapter asks one question in several rows

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4495 | **Found by:** the fifth review of the two-plane page, 2026-12-31, chosen by the owner | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_an_element_opens_inside_its_table.py`

## Motivation

With every chapter open the page of a build of 131 elements asks 45 questions. Several are parts of another, such as four on the cores, and five say that nothing was found.

## Decomposition

surfaces: `PARTS`, `SOUGHT` and `foldParts` in `bga/viewer/chapters.js`, `bga/viewer/sections.js`, `bga/viewer/nav.js`, two questions in `bga/schemas.py`
inputs: a lead that is absent, a part that is absent; one empty search and several; a link to a part, Jump to, Expand all, paper
track: mechanical

## Required Fix

In `bga/viewer/chapters.js` a question that is part of another stands under it, and the searches of a chapter that found nothing are one line that says what was looked for.

## Out of Scope

What a block says, and which blocks a run publishes.

## Acceptance Test

`tests/unit/test_an_element_opens_inside_its_table.py`: no part stands as a row of its own, and each chapter has at most one line for what found nothing, which names each search it holds. Mutation: an empty search left as its own row.

## Outcome (round 371, 2026-12-31) — 🟢 Done

Every chapter open, `fdsdk@798668ba`. The builds, the export and the command are those of `UX-4620`,
whose `rows` counts the sections in sight in the chapters (macro: 55 before, 38 after):

```text
                                        before   after
rows                                        59      37
rows that say nothing was found, of them     5       1
```

The acceptance test is `python3 -m pytest -q tests/unit/test_an_element_opens_inside_its_table.py`: 19 passed in 6.69 s.

A part keeps its own address: a link, Jump to and Expand all open the question round it. Two tables one inside the other both kept their tools
at the top of a phone, and the outer covered the row a jump had landed on; the outer now gives the edge up to an open part. A section that
found nothing stayed in sight while another table had the focus.

| mutation | reddened |
|---|---|
| an empty search left as its own row | `test_an_element_opens_inside_its_table.py`, each question once |
| a part left as its own row | the same |
| the line leaves one search unnamed | the same |
| both tables keep their tools at the top | `test_print_and_find_reach_the_content.py` |
| an empty section shown over the focus | `test_the_rail_says_it_is_not_the_way_out.py` |

Limits: the 4,100-element class's words 15,200 to 15,500 (15,353 read), and the 50-element class's opened height 15,000 down to 8,000 (7,224).

**Deviation from the Required Fix:** none.
