# UX-4681: the chips of the blast box are drawn nowhere

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** document review 79, 2027-01-01 | **Serves:** R7 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Lows:** none · no reader meets it, the function is never called

**Guard:** none — open, no guard named yet

## Motivation

`blastChips` in `bga/viewer/part_elements.js` has a test and no caller: the new page does not offer the top targets as chips.

```text
$ git grep -n blastChips -- bga tests
bga/viewer/part_elements.js:72:export function blastChips(payload, onPick, make) {
tests/unit/test_one_click_from_investigation.py:514:const node = views.blastChips(
```

## Decomposition

surfaces: `bga/viewer/part_elements.js`, `tests/unit/test_one_click_from_investigation.py`
inputs: none beyond the tree
track: mechanical

## Required Fix

Remove the function and its test.

## Out of Scope

The blast box itself.

## Acceptance Test

`git grep blastChips` finds nothing in `bga/viewer`, and the page's tests pass.
