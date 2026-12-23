# UX-2848: the largest saving on the page is an info row below three smaller ones

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_hero_leads_with_the_largest_saving.py`

## Motivation

On the freedesktop-sdk capture of 2026-12-20 the libxml2 on doxygen edge is worth −78.3% of the rebuild, 42.3 min. The
page's hero offers cmake 14.2, python3 2.0 and doxygen 7.8 min, in path-time order, so 2.0 stands above 7.8. The edge
is an Info finding low in the list. Key Findings has a third order: cmake, openssl, doxygen.

An edge is a question for the recipe's author, not a fix, so it may not be the first action. It should not be hidden
by its severity.

## Decomposition

surfaces: the page's hero (`bga/viewer/decision.js`), the pruning-edge finding's severity, the ranking's order
inputs: an edge worth more than every element, one worth less, no edge, equal savings
journey: what do I fix first
gap: three rankings answer one question, and none of them starts with the largest number

## Required Fix

The hero's rows are ordered by the saving they print, and an edge worth more than the first row is named beside them
as a question. Key Findings uses the same order.

## Out of Scope

Whether the edge is needed (`UX-2843` and `UX-1680`).

## Acceptance Test

On a planted run with an edge worth more than any element the edge is in the hero and the printed savings never
increase down the list; restoring path-time order reddens it.

## Outcome (round 264, 2026-12-23)

The time table still picks its rows by time (`UX-76`) and lists them by the saving each prints, and the hero reads that
order. `headline.top_question` is a build edge worth more than every listed action; the report prints it under the
diagnosis and the page under the list, linked to the pruning finding, never as an action.

`python3 -m bga.cli analyze /root/walk5/E/run -f json`, `headline.top_actions` in minutes:

| capture | before | after |
|---|---|---|
| 2026-12-20 (E) | cmake-stage1 14.2, python3 2.0, doxygen 7.8 | cmake-stage1 14.2, doxygen 7.8, bison 2.5 |
| cold (D) | gcc-base 33.5, gcc 29.1, cmake-stage1 14.8 | gcc-base 33.5, gcc 29.1, gcc-stage2 26.9 |

```text
Worth asking: Does components/libxml2.bst need components/doxygen.bst to build? Without that edge the replayed build is 42.3 min shorter, more than any single fix listed here.
```

It is asked on C, D, E and F, and not on LLVM, which has no pruning edge.

`python3 -m pytest -q -n0 tests/unit/test_the_hero_leads_with_the_largest_saving.py` prints `9 passed`; under each
mutation:

| mutation | output |
|---|---|
| path-time order restored | 3 failed, 6 passed |
| an edge worth the same as a fix is asked | 1 failed, 8 passed |
| the page drops the question | 1 failed, 8 passed |

Deviation: `UX-76`'s guard asserted the table's row order as well as its population; it now holds the population, and
the order moved to this row's.
