# UX-4654: the side of the page is a second page

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4651 | **Found by:** the plan of the new report page, 2026-12-31, chosen by the owner | **Serves:** R1, R3 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_header_holds_the_page_s_tools.py`

## Motivation

The side list holds the questions, the sections under them, folds of folds, a search, two step buttons, two fold buttons, a link button and a check box. The header holds the tool's name and "Build of". A phone opens on a header, then a list to unfold, then the report.

## Decomposition

surfaces: `bga/viewer/index.html`, `nav.js`, `wireJumpBox`, `stampIdentity` and `boot` in `app.js`, `labelFold` in `chapters.js`, `style.css`
inputs: a served page with a store of one, two and more runs; a saved page; a run with a timeline; 1,440 and 390 px; a target name longer than its row
track: judgement

## Required Fix

The header says which build and when, and holds the search, who to show first for, and one menu for the rest. The side list is the questions. A phone has the list as one select, in the row of the header that stays. Search answers open under the box: elements with their time, longest first, then questions, then programs. `/` finds; `[` and `]` step.

## Out of Scope

What the first screen says (`UX-4655`). The empty reader tags the other parts still declare: they go when those parts are redrawn.

## Acceptance Test

`tests/unit/test_the_header_holds_the_page_s_tools.py`. Mutations: a section joins the side list; the phone's select presses nothing.

## Outcome (round 379, 2026-12-31) — 🟢 Done

**Premise.** Held. On the 487-element build the side list held 258 words over six questions, and the header the tool's name.

**The gap, measured.** Before, on that build's saved page at 1,440 px: 258 words in the side list, 617 words in sight, 11,590 nodes, 631,858 bytes. At 390 px the list was a drawer to unfold.

**After.** The side list is 28 words, one button a question. The header holds the build's name and day, the search, who to show first for, and one menu: the link, open and shut everything, the Markdown box, the run as JSON, the hand-off, the builds of the store and the keys. At 390 px the list is a select in the row that stays, with the search and the menu. With `UX-4655` on top: 567 words in sight, 11,475 nodes, 628,680 bytes; `nav.js` 47,905 to 30,423 bytes, `style.css` 117,136 to 104,518.

What the list linked, the search finds: every question and block by its heading, named folds, table views, elements by the time they took, programs. A group that is cut says how many it holds.

Mutations, on `tests/unit/test_the_header_holds_the_page_s_tools.py`:

| mutation | reddens |
|---|---|
| a section joins the side list | `test_the_side_list_is_the_questions`, both widths |
| the phone's select presses nothing | `test_a_question_chosen_is_opened_under_what_stays_of_the_header`, both widths |
| the page reads its JSON from the block a small report has | `test_a_saved_report_hands_over_what_it_holds`, packed |

**Deviation.** The search does not list actions on an element (focus, trace, blast): they stand on its card, one press away. Rewriting the older tests found that the menu stayed open over the page after "Open everything"; it shuts now and gives the keyboard back.
