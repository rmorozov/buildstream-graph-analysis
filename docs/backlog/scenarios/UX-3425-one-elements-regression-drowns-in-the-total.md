# UX-3425: a regression in a few elements drowns in the build's total

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the advisor's review of PR 531, 2026-12-24 | **Serves:** R1, R3 | **Topic:** cli | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`compare` reads the whole build's total against the range of the unchanged elements (UX-3415). In a build of 300 elements where
ten were re-keyed, those ten are a few percent of the total, so what they did is inside the range. The advisor's simulation,
100 pairs with log-normal times: a +25% on the ten re-keyed elements was named in 3, and on the single longest one in 26, with 3
called `improved`. That script is not committed; the figures are to be measured again before the design.

## Decomposition

surfaces: `decide` in `bga/shift.py`, `_total_kind` and `_straddles` in `bga/compare.py`, the page's compare chapter
inputs: many elements and few re-keyed; the re-keyed one the longest; heavy-tailed noise; five controls
journey: R1 changed one element and asks whether it got slower
gap: the elements that the change reached are never judged by themselves

## Required Fix

The re-keyed elements' summed time, their own noise included, is judged against the unchanged elements' range and said beside the
total's verdict.

## Out of Scope

The gate (UX-3424).

## Acceptance Test

On seeded pairs of 300 elements with ten re-keyed, a planted +25% is named in most, and nothing changed gives a direction in at
most 5 of 100, with a heavy-tailed cell among them; judging the total alone reddens it.
