# UX-4624: the fixes stand twice, and the larger one comes last

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4496 | **Found by:** the sixth review of the two-plane page, 2026-12-31, chosen by the owner | **Serves:** R1, R3 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_page_opens_on_one_plan.py`
**Raises:** `tools/bga_view.py` - the budget's comment gains the line that says why it moved.

## Motivation

The first screen lists three fixes with what each saves alone. The time chapter lists five, three of them others, with boxes and the length the path is left with. A reader meets two lists of what to fix and must join them. A dependency worth 11.6 min, twice the best fix, is a line of text under the first list with no command.

## Decomposition

surfaces: `renderDecision` and `renderAsk` in `bga/viewer/decision.js`, `renderHorizon` in `bga/viewer/element.js`, `bga/viewer/app.js`, `linkNames` in `bga/viewer/format.js`, `bga/viewer/style.css`, styleguide §3r
inputs: a build the path sets, one its builders set and one its scheduler sets; a ranked fix the plan does not hold; a fix with no element; no question; no step; a box left out, served and exported; paper; 390 px
track: mechanical

## Required Fix

In `bga/viewer/decision.js` the list of what to fix is the published plan where the path sets the length, with a dependency worth more than any fix above it. What ranked the fixes is one fold.

## Out of Scope

What the plan or the ranking says, and the terminal's report.

## Acceptance Test

`tests/unit/test_the_page_opens_on_one_plan.py`: the rows are the plan's, each with its published length and command, the question is above them with its own, and a build the path does not set keeps its ranked list. Mutation: the question after the list.

## Outcome (round 372, 2026-12-31) — 🟢 Done

How: `python3 -m tools.bga_view RUN --export page.html` on round 371's page and on this change, then
`PYTHONPATH=. python3 docs/audits/data/round-371/page_heights.py page.html`. The build is `fdsdk@798668ba` of round 352, 131 elements built;
`macro` is `tests/fixtures/macro_micro`, which the tree carries.

```text
                          fdsdk@798668ba        macro
px                       before    after    before   after
landed, 1200              2,298    2,323     2,051   1,990
landed, 390               3,792    3,990     3,278   3,271
every chapter open, 1200  7,323    6,621     6,991   6,304
every chapter open, 390  11,529   10,694    10,690   9,752
paper, A4 pages              92       91         -       -
```

The landed page of the real build is a little longer, not shorter: it holds the six fixes and the question where it held three, and the time
chapter no longer repeats them. The lists of fixes on the page went from two to one, and the question is a row with its saving and its command.

```text
$ python3 -m pytest -q tests/unit/test_the_page_opens_on_one_plan.py
34 passed in 14.33s
```

The plan leads only where the critical path sets the length. On a build its builders set, the ranked list stays, since no fix there shortens it.

| mutation | reddened |
|---|---|
| the question stands after the fixes | `test_the_page_opens_on_one_plan.py`, asked first |
| the question's two elements swapped | the same |
| the plan leads whatever sets the length | the same, a path that does not set it |
| a row loses its command | the same, a running total |
| the ranked reasons are lost | the same, one fold |
| two commands are primary | the same, a running total |
| a bar draws the saving | the same |
| the answer starts from another length | the same |
| a fix left out dims nothing | the same, a fix left out |
| a figure moved into the fold stays hidden | the same, one fold |
| a plan keeps the box's column on paper | the same, on paper |

Limits: the page's own half of an export 203,000 to 208,000 bytes, 207,241 read, for all three tasks of the round.

**Deviation from the Required Fix:** none.
