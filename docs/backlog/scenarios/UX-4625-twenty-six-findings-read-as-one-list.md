# UX-4625: twenty-six findings read as one list

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4484 | **Found by:** the sixth review of the two-plane page, 2026-12-31, chosen by the owner | **Serves:** R1, R3, R4 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_page_opens_on_one_plan.py`

## Motivation

Findings are rows in one list by severity: five open and 21 behind a line that counts severities. Two on the critical path stand apart with one on rebuilds between them, and the line says nothing of what it hides.

## Decomposition

surfaces: `TOPICS`, `groupTopics` and `renderFindings` in `bga/viewer/sections.js`, `markSince` in `bga/viewer/chapters.js`, `bga/viewer/style.css`, styleguide §3r
inputs: five findings and six; a note on a finding; two High ones in a topic; a finding new since the run before; a finding the table does not hold; a link, Back, Expand all, find-in-page, paper; more than 25
track: mechanical

## Required Fix

In `bga/viewer/sections.js`, past five findings each stands under one of five topics, which is a row with its gravest severity, its first finding's words and its count.

## Out of Scope

What a finding says, its severity and its order.

## Acceptance Test

`tests/unit/test_the_page_opens_on_one_plan.py`: every finding the code can write has one topic, each stands under one shut row that says how many and how many are High or new, and a link opens it. Mutation: an id left out of the table.

## Outcome (round 372, 2026-12-31) — 🟢 Done

The build is `fdsdk@798668ba`, exported as in `UX-4624`; it has 26 findings:

```text
                                   before              after
rows of the shut list                   6                  5
findings a shut row says nothing of    21                  0
rows on the critical path          2, apart  1, "2 high of 4"
```

The acceptance test is `python3 -m pytest -q tests/unit/test_the_page_opens_on_one_plan.py`: 34 passed in 14.33 s.

A page of five findings or fewer keeps its rows. A topic opens on 25 cards, as the list did. Expand all, a link, Back and find-in-page each open a topic;
the first form of Expand all passed them by, and an older guard said so.

| mutation | reddened |
|---|---|
| a finding is in no topic | `test_the_page_opens_on_one_plan.py`, one topic |
| a topic stands open | the same, one shut row |
| the count leaves out how many are High | the same |
| the row says its last finding | the same |
| a new finding is not counted | the same, new findings |
| Show all leaves shells | `test_a_fold_bounds_its_interactive_descendants.py` |
| a topic keeps the marker's column on paper | `test_the_page_opens_on_one_plan.py`, on paper |

The landing on the findings is the page's end now, so three pointer paths of `test_pointer_travel_is_a_budget.py` are up to 1.8 bits longer; they are re-based there.

**Deviation from the Required Fix:** none.
