# UX-4633: findings stand away from the question they answer

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4625 | **Found by:** the ninth review of the two-plane page, 2026-12-31, chosen by the owner | **Serves:** R1, R3 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_findings_stand_with_their_question.py`
**Raises:** `tools/bga_view.py` - the budget's comment gains the line that says why it moved.

## Motivation

The first chapter holds 26 findings in five topics. *Was the machine used well?* is answered three chapters further down, and what the analyzer found about the cores is not there. A reader meets each subject twice.

## Decomposition

surfaces: `ANSWERS_IN` and `seatFindings` in `bga/viewer/sections.js`, `sayFindings`, `markSince` and the chapter table in `bga/viewer/chapters.js`, `readerLead` in `bga/viewer/decision.js`, `bga/viewer/style.css`, styleguide §3u
inputs: more than five findings and five or fewer; a kind the page knows and one it does not; a critical one; a note on another; more than a chapter opens on; a run with one before it; an older link; 390 px
track: mechanical

## Required Fix

In `bga/viewer/sections.js` each finding stands in the chapter whose question it answers, one row a chapter, worst first. In `bga/viewer/chapters.js` a shut chapter says how many it holds and how grave the worst is, and a critical one in its own words. Five or fewer stay a list.

## Out of Scope

What a finding says, its severity, and the order inside `findings[]`.

## Acceptance Test

`tests/unit/test_findings_stand_with_their_question.py`: every published finding is in one chapter, the one the table names, worst first. Mutation: a kind left out of the table.

## Outcome (round 375, 2026-12-31) — 🟢 Done

How: `python3 -m tools.bga_view RUN --export page.html` on round 374's page and on this change. The build is `fdsdk@798668ba` of round 352, 131
elements built, a copy of which the tree does not carry.

```text
fdsdk@798668ba                                before    after
rows of findings in the first chapter            5        0
chapters that hold their own findings            0        5
the page as it lands, 1200 px                2,289    1,945
the page as it lands, 390 px                 3,884    3,137
```

*Where did the time go?* reads *2 high · 6 findings* while it is shut, and the link opens the chapter and its row.

| mutation | reddened |
|---|---|
| a kind is left out of the table | `test_the_page_opens_on_one_plan.py`, every finding has one chapter |
| an unknown kind stands with the time | `test_findings_stand_with_their_question.py`, every finding is in one chapter |
| a list of five is spread too | `test_findings_stand_with_their_question.py`, a few stay together |
| a long list is not spread | `test_findings_stand_with_their_question.py`, every finding is in one chapter |
| the count of the gravest is the count of all | `test_findings_stand_with_their_question.py`, a shut chapter says how many |
| the count on the shut chapter is one more | the same |
| the count of a row is all of them | `test_findings_stand_with_their_question.py`, every finding is in one chapter |
| the row says its last finding | `test_findings_stand_with_their_question.py`, a critical one is said |
| a critical one is a count only | the same |
| the shut chapter's line stays when it opens | `test_findings_stand_with_their_question.py`, the link opens the chapter |
| a card that opens with its row is not written | `test_findings_stand_with_their_question.py`, a long list is bounded |
| *Show all* shows empty cards | the same |
| a chapter's findings have no JSON of their own | `test_every_step_past_a_bound_is_bounded.py`, each path lands in its control |

The one about a card that is not written passed the first form: no page of the guard had more findings than are written at once. One with 60 more has.

**Deviation from the Required Fix:** none.
