# UX-4630: the plan names what to fix and not why it is slow

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4627 | **Found by:** the eighth review of the two-plane page, 2026-12-31, chosen by the owner | **Serves:** R1, R3 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_fix_says_why_it_is_slow.py`
**Raises:** `tools/bga_view.py` - the budget's comment gains the line that says why it moved.

## Motivation

*What to fix first* names six elements and gives no reason for any. The reason, the program that took the CPU, is three presses away in each element's card. Under the list stand a second kind of row, its own *Why*, a fold and a note.

## Decomposition

surfaces: `renderHorizon` and `horizonRow` in `bga/viewer/element.js`, `renderDecision` in `bga/viewer/decision.js`, `bga/viewer/style.css`, styleguide §3t
inputs: a build with two planes, one with one; an element that kept its cores and one that did not; a step about an element of the plan and one about none; a page that travels and one that does not
track: mechanical

## Required Fix

In `bga/viewer/element.js` each row of the plan says what the element took, the program that took most of its CPU, and the cores it kept busy where that is under half of what it was granted. In `bga/viewer/decision.js` what is under the list is one line.

## Out of Scope

The order of the plan, and a build its path does not bound.

## Acceptance Test

`tests/unit/test_a_fix_says_why_it_is_slow.py`: each row's sentence is the published figures', and one line follows the list. Mutation: the reason of another element.

## Outcome (round 374, 2026-12-31) — 🟢 Done

How: `python3 -m tools.bga_view RUN --export page.html` on round 373's page and on this change. The build is `fdsdk@798668ba` of round 352, 131
elements built, a copy of which the tree does not carry.

```text
fdsdk@798668ba                                before    after
fixes of the plan that say why, of 6             0        6
things that stand under the list                 4        1
```

The plan now reads *git, 24.5 min, 74.6% of its CPU is lto1* and *4.6 min, 39.0% of its CPU is ruby, 1.6 of 4 cores busy*. The cores are named only where the
analyzer advises on width, so an element whose processes waited for a full host is not told it is too narrow.

```text
$ python3 -m pytest -q tests/unit/test_a_fix_says_why_it_is_slow.py
34 passed in 20.13s
```

| mutation | reddened |
|---|---|
| the reason is another element's | `test_a_fix_says_why_it_is_slow.py`, the row says |
| the row loses its time | the same |
| the cores of every element | the same |
| the cores of none | the same, all three met |
| every step stands in sight | `test_a_fix_says_why_it_is_slow.py`, one line under the list |
| every step is held | the same |
| the note on running a command stands loose | the same |
| the fold does not name the note | the same |

**Deviation from the Required Fix:** none.
