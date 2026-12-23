# UX-2716: a grep pattern's capitals travel in an anonymized command line as task words

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** verifier on UX-2230, round 253, 2026-12-22 | **Serves:** R5 | **Topic:** capture | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_pseudonym_is_keyed_stable_and_shaped.py::test_only_a_task_key_keeps_its_capitals`

## Motivation

`pseudonymize_identifier` reads any `|` as a task key (`lib/a.bst|BUILD|BUILD|0`) and keeps its words in capitals. A
command's argument goes through the same function, so `grep -E 'x|ACME_CORP|y'` exported with `ACME_CORP` in it.

## Decomposition

surfaces: `bga/anonymize.py`'s `pseudonymize_identifier`
input classes: a task key, a pattern with `|` and no element
journey: `capture` -> `bundle --anonymize`
guards: the task key keeps its words, the pattern keeps none

## Required Fix

Only a key that starts with an element keeps its words.

## Out of Scope

A task key whose element has no `.bst`: its words become pseudonyms.

## Acceptance Test

`x|ACME_CORP|y` keeps no part and `lib/a.bst|BUILD|BUILD|0` keeps `BUILD|BUILD|0`; reading any `|` as a task key reddens it.

## Outcome (round 253, 2026-12-22)

```text
before   x|ACME_CORP|y -> f-ke|ACME_CORP|f-gr
after    x|ACME_CORP|y -> f-ke|f-l6mz6fmdd8r8aaol|f-gr
```

The mutation, any `|` read as a task key, reddens the guard. Deviation: none.
