# UX-2848: the largest saving on the page is an info row below three smaller ones

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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
