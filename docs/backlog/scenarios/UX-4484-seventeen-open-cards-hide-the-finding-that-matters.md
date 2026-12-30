# UX-4484: seventeen open finding cards hide the ones that matter

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the design review of the two-plane page, 2026-12-30, chosen by the owner | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_finding_is_a_row.py`

## Motivation

On the same build the findings are 5,133 of the landed page's 8,083 px: 17 open cards, each with its detail, its evidence, its command and its copy control.
Severity is a line at a card's edge, so the order is seen and the weight is not.

## Decomposition

surfaces: `renderFindings` in `bga/viewer/sections.js`, `revealAndLand` in `bga/viewer/chapters.js`, `bga/viewer/style.css`, styleguide §3m
inputs: a finding with a step, one with a command, one without either; an indented note; more findings than the bound; a link, find-in-page and paper
track: mechanical

## Required Fix

In `bga/viewer/sections.js` a finding is one row of severity, title and next step, and its body opens under it. A link to it opens it.

## Out of Scope

The findings behind `Also noted`, which one press opens already.

## Acceptance Test

`tests/unit/test_a_finding_is_a_row.py`: at both widths every row lands shut with nothing to press but itself, and a link opens its row. Mutation: a link that leaves it shut.

## Outcome (round 361, 2026-12-30) — 🟢 Done

The section is 1,199 px on that build and 1,075 on the one of 43 elements (from 4,792). A row is a `details`: the browser's find opens it, and paper prints it open.
The landed bound went 7,600 -> 5,300 px, and the compact ones 8,500 -> 4,650 and 11,400 -> 5,500. The `?` of a finding costs one press more.

| mutation | reddened |
|---|---|
| rows land open | `test_it_lands_shut_with_its_severity_and_title_and_nothing_to_press_but_the_row` |
| a link leaves the row shut | `test_a_link_to_a_finding_opens_its_row` |
| every title bold | `test_only_a_high_title_is_bold` |
| a noted finding folded twice | `test_a_noted_finding_is_not_folded_twice` |

**Deviation from the Required Fix:** none. An element that a step names is linked in the row's body: a link inside a control is not one a keyboard can tell apart.
