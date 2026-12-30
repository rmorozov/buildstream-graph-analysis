# UX-4486: twenty-four element cards are a third of the open page

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4484 | **Found by:** the review of the new two-plane page, 2026-12-30, chosen by the owner | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_an_element_card_is_a_row.py`

## Motivation

With every chapter open, the page of a build of 131 elements is 61,108 px tall at 1440 and 125,935 at 390. The 24 element cards are 19,533 px of it, 330 to 1,520 each.
Which element matters is not to be seen without reading them all.

## Decomposition

surfaces: `elementSection` in `bga/viewer/element.js`, `collapsible` in `bga/viewer/nav.js`, `revealAndLand` in `bga/viewer/chapters.js`, `applyFocus` in `bga/viewer/focus.js`, `bga/viewer/style.css`, styleguide §3n
inputs: an element with a saving, one with advice only, one that took 0 ms, one opened on demand; a link, focus, Expand all, paper
track: mechanical

## Required Fix

In `bga/viewer/element.js` a card is one row of name, what it took, what fixing it is worth and its first advice, and its body opens under it. Every way in opens it.

## Out of Scope

Which elements get a card, and in what order.

## Acceptance Test

`tests/unit/test_an_element_card_is_a_row.py`: at both widths every card lands shut with its name and what it took, and a link, focus and Expand all open it. Mutation: a link that leaves it shut.

## Outcome (round 362, 2026-12-30) — 🟢 Done

```text
every chapter open, px     before     after rows   after UX-4486 to UX-4489
131 built, 1440 px         61,108     43,478       25,641
131 built, 390 px         125,935     90,945       45,827
43 built, 1440 px          56,344          -       25,676
```

A row is a `details`, as a finding's is. It takes the place of the card's own fold button, and Collapse all reaches it.

| mutation | reddened |
|---|---|
| cards land open | `test_it_lands_shut_with_its_name_and_what_it_took` |
| a card not drawn yet reserves 600 px | the same |
| a link leaves the row shut | `test_a_link_and_focus_open_it_and_focus_keeps_every_name` |
| focus leaves the row shut | the same |
| focus hides the other names | the same |
| focus leaves its row open | `test_unfocusing_hands_each_box_back` |
| the first advice, not the gravest, on the row | `test_a_row_says_the_gravest_advice_its_card_has` |
| every row kept under one name in a link | `test_a_link_opens_the_rows_that_were_open_and_no_other`, `test_focus_is_one_step_back` |
| a table in a row named by the section's head alone | `test_no_table_has_an_empty_name` |
| a second link leaves the first landing running | `test_a_second_link_ends_the_first_landing`: the page is 9,229 px off, back at the first |
| Expand all passes the rows by | `test_expand_all_and_collapse_all_reach_it` |
| "saves" for "saves up to" on the row, on an action, in the plan's total, in a picked plan or in a box's hint, or the row without its basis | `test_a_saving_is_said_as_a_ceiling`, six of six |

The acceptance test, on the pages of `tests/pages.py`:

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_an_element_card_is_a_row.py
14 passed in 5.85s
```

CI ran 91 test files the round had not, and found two faults. Every row had one name in a link, so Back or a pasted link opened them all, the
findings' rows too. And a table inside a row had no name for a screen reader. Six guards moved with the rows: a landing nearer the top, a
card that can stand where the test wants it, a name beside its figures at 390 px.

**Deviation from the Required Fix:** none. The guard found the page still reserving 600 px for a card it had not drawn yet; a card is no longer drawn late.
