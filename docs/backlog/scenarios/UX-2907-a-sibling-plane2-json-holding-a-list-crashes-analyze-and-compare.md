# UX-2907: a sibling plane2.json holding a JSON list crashes `analyze` and `compare`

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2900 | **Found by:** round 265's verifier, 2026-12-23 | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`bga analyze` and `bga compare` read a sibling `plane2.json` beside the run. When that file holds a JSON list, not an
object, they fail with `'list' object has no attribute 'get'` instead of saying what is wrong with the file. A reader
gets a traceback where a sentence would name the file and the fault.

## Decomposition

surfaces: the sibling report loader that `compare` and `analyze` share in `bga/`; `correlate`'s refusal of a report
without `by_element`, the wording to match
inputs: a run with a `plane2.json` sibling holding `[]`, and the same holding `{"by_element": {}}`
journey: a reader points `analyze` or `compare` at a run whose sibling report is damaged
gap: a non-object report is not refused; it crashes on the first `.get`

## Required Fix

A report that is not an object is refused with a sentence naming the file, as `correlate` already does for a missing
`by_element`. The refusal reaches the caller the way the missing-`by_element` refusal does, not as a traceback.

## Out of Scope

The Plane 2 schema itself, and the page.

## Acceptance Test

For `analyze` and for `compare`, a sibling `plane2.json` holding a JSON list is refused with one sentence that names
the file and exits as the missing-`by_element` case does; a guard reddens when the list is passed to the `.get` call.
