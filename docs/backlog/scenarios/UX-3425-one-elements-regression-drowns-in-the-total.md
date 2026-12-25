# UX-3425: a regression in a few elements drowns in the build's total

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the advisor's review of PR 531, 2026-12-24 | **Serves:** R1, R3 | **Topic:** cli | **Area:** bga | **Shape:** mechanical | **Reading:** container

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

## Decision

Files: bga/shift.py, bga/compare.py, bga/schemas.py, bga/report/text.py, bga/report/ci_comment.py, bga/viewer/chapters.js, docs/guides/cli.md, tests/unit/test_the_changed_elements_are_judged_by_themselves.py
Guard: `tests/unit/test_the_changed_elements_are_judged_by_themselves.py`
Mutation: the total judged alone; the group's own noise left out; the gate not told

- **Statistic:** the re-keyed elements' summed time over what the unchanged elements' ratio predicts. Its noise is the unchanged elements'
  scatter carried to the changed ones' lengths, by time or by its root, the wider; 3 errors, times n/(n-1) for few unchanged ones.
- By time alone named 9% of builds that changed nothing among short elements; the root alone 2 to 11%; both, widened, at most 4%.
- **It settles, it does not replace:** the total at the ratio still has to be over 1% (or the threshold). Only where the range of
  the unchanged elements leaves its direction open do the changed ones give it, to the verdict and the gate alike.
- Said under every verdict where it was measured, with the size of change that would not show.
- An element whose key a run does not know is in neither group.

## Out of Scope

The rule of UX-3424, where nothing re-keyed was timed.

## Acceptance Test

On seeded pairs of 300 elements with ten re-keyed, a planted +25% is named in most, and nothing changed gives a direction in at
most 5 of 100, with a heavy-tailed cell among them; judging the total alone reddens it.
