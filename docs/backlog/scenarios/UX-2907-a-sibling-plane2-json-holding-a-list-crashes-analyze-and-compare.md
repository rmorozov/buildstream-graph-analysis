# UX-2907: a sibling plane2.json holding a JSON list crashes `analyze` and `compare`

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2900 | **Found by:** round 265's verifier, 2026-12-23 | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_report_that_is_no_object_is_said_not_crashed_on.py`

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

## Decision

`plane2.read_report` is the one reader: `analyze`, `floors`, `sweep`, `view` and `compare` get a `ValueError` in words from it, and their existing
"could not be read ... continuing without it" warning carries it. The sibling is optional, so the run is still analyzed.

## Outcome

Round 312, 2026-12-25. `macro_micro` with `[]` as its `plane2.json`, `main` at `698d477bb` and here:

```text
main  analyze, floors, view    exit 2, 'list' object has no attribute 'get'
      compare                  the same, as a traceback
here  all four                 exit 0, and on stderr
      Warning: --plane2 <run>/plane2.json could not be read (it holds a JSON list, not a report object); continuing without it
```

| mutation | reddened |
|---|---|
| no object check | 10 cells |
| the "recorded nothing" question reads the file itself | `test_a_report_nothing_could_be_read_from_is_not_one_that_recorded_nothing` |
| `correlate` catches a JSON error only | `test_correlate_refuses_one_that_is_not_utf_8` |
| `analyze` catches a JSON error only | 12 cells |

`correlate` on a file that is not UTF-8 was a traceback on `main` and is its JSON refusal now.

The guard's inputs are a list, a string, `null`, a cut file and one that is not UTF-8.

**Deviation from the Required Fix:** the Acceptance Test asks for the exit of a report without `by_element`. For `analyze` and `compare` that is 0, with the run
analyzed; `correlate`, which was asked for the join, refuses both with 2 as before.
