# UX-4653: a trial answers for another build than the one on screen

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-4652 | **Found by:** the plan of the new report page, 2026-12-31, read in code | **Serves:** R1, R3 | **Topic:** viewer | **Area:** tools/bga_view.py | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_trial_asks_the_build_on_screen.py`

## Motivation

`bga view` shows an earlier build with `?run=`. The box "what if I fix these" and the box "what rebuilds if I change this" then ask the server without naming the build, and the server answers for the newest one. The answer is right for a build the reader is not looking at, and nothing says so.

## Decomposition

surfaces: `_blast`, `_whatif` and `_root_for` in `tools/bga_view.py`, the two requests in `bga/viewer/app.js`, `drawParts` in `bga/viewer/chapters.js`
inputs: no `?run=`, the newest build, an earlier one, an unknown one
track: judgement

## Required Fix

The page sends the build on screen with each trial and the server answers for it; a build the store does not hold falls back to the one the server was started on, as every other document does. The seam a part draws through (`drawParts`) comes here too, so that the parts can be replaced one at a time.

## Out of Scope

New trials.

## Acceptance Test

`tests/unit/test_a_trial_asks_the_build_on_screen.py`. Mutation: the page leaves `?run=` out.
