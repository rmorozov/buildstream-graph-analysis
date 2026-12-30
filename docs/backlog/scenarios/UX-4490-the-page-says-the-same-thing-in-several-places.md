# UX-4490: the page lists the same fixes and figures in several places

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4486 | **Found by:** the second review of the new two-plane page, 2026-12-30, chosen by the owner | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_page_says_each_thing_once.py`

## Motivation

On the page of a build of 131 elements the fixes are listed four times and the critical path twice, and 13 findings stand open.
The first screen is 3,756 px at 1440 and 7,636 at 390, and most of its second half repeats its first.

## Decomposition

surfaces: `SECTION_ORDER` and `foldTwins` in `bga/viewer/chapters.js`, `findings` in `bga/viewer/sections.js`, `bga/viewer/nav.js`, `bga/viewer/viewstate.js`, styleguide §3o
inputs: a section that repeats a drawing, one whose drawing is absent, more than five High findings, a link to a repeat, Expand all, paper
track: mechanical

## Required Fix

In `bga/viewer/chapters.js` a section that repeats what stands above it is one line under it, and in `bga/viewer/sections.js` the findings open on five and count the rest. Every way in still reaches them.

## Out of Scope

What the sections and findings hold.

## Acceptance Test

`tests/unit/test_a_page_says_each_thing_once.py`: at both widths a repeat is one line directly under its drawing and a link opens it; no High finding is held back and the count is right. Mutation: a link that leaves the repeat shut.

## Outcome (round 363, 2026-12-30) — 🟢 Done

The 131-element build, both planes, in one browser:

```text
px                          before    after
landed, 1440                 3,748    2,434
landed, 390                  7,027    4,323
every chapter open, 1440    25,576   17,327
every chapter open, 390     39,147   26,701
```

Five sections are one line under what they repeat: the headline, the split of the build, the critical path's table, the horizon's table and the joint saving.

| mutation | reddened |
|---|---|
| a link that leaves the repeat shut; the repeat before its drawing; its size unsaid | `test_a_repeat_is_one_line_under_its_drawing_and_a_link_opens_it` |
| the later findings, or a block's figures, left out of Expand all; Back leaves open what Expand all opened | `test_every_way_in_reaches_what_a_line_holds` |
| a card that reads only the rows shown; a link that does not show its row | `test_a_card_names_and_lands_a_row_its_table_holds_back` |
| a High finding held back; the noted ones not counted | `test_the_findings_open_on_their_gravest_and_count_the_rest` |

The acceptance test, on the pages of `tests/pages.py`:

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_a_page_says_each_thing_once.py
16 passed in 6.9s
```

A focus on one element dims the rows a table holds out of the document too, or the press that shows them would undo it. The rail marks the
section a link landed on, now that one can end above the line it is read by.

Each fold against each way to it, on the 131-element build at 1440 and 390 (review of pull request 614):

| fold | Expand all, Collapse all | a link | paper | Back and Forward over Expand all |
|---|---|---|---|---|
| later findings, with the noted ones | was shut, now both | opens it | open | was left open, now as it was |
| the five repeats | both | opens it; the rail and the jump box are links | open; the path is a section of its own there | was left open, now as it was |
| the claims, and every "All N figures" | was shut, now both | to a claim opens it; to the block lands on its sentence | open | was left open, now as it was |
| rows past the first ten | not a fold: "Show N more rows", the count, All rows | an element card's "Also in" named only the shown rows, now each one, and lands it | "N more rows, not printed" | by the table's own state |

"Also in" lost 11 of its 102 links with the bound at ten; it holds 134 now.
A table's filter reads the rows held back too, and the reader choice shuts nothing.

**Deviation from the Required Fix:** none.
