# UX-4420: one of two elements with one cache key is lost from the run

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 358, asking why `bga blast` named `components/cryptsetup.bst` once too often in two reviews, 2026-12-30 | **Serves:** R1, R2, R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_two_elements_with_one_key_are_two_builds.py`

## Motivation

On `fdsdk@2a2675bb` the blast set has 58 elements and the run's trace 57. BuildStream built 58, and its own summary, which the run keeps, says so:

```text
trace 57  {'processed': 58, 'skipped': 300, 'failed': 0}

[405d4bc6][   build:components/_private/cryptsetup-lvm2-stage1.bst] START   ...
[405d4bc6][   build:components/cryptsetup.bst     ] START   ...
```

A cache key does not hold the element's name, so two `filter` elements with one parent and one configuration have one key.
The log reader opens a task by the key alone. The second START then reads as a step inside the first element, so that element is not in the trace and its time is counted to the first one.
4 of the 151 stored bundles have it, all with this pair. In a non-strict build an element whose key is not known yet prints `????????`, so any two of those collide as well.

## Decomposition

surfaces: tools/bst_log_to_chrome_trace.py
inputs: the two elements overlap, or one ends before the other starts; a wrapped log and a raw one; one element fetched and built under one key
track: mechanical

## Required Fix

A task is one key, one action and one element, in the wrapped and the raw reader, and each element has its own lane in the Chrome trace.

## Out of Scope

A warning where the trace and BuildStream's summary disagree on the number of elements built.

## Acceptance Test

`python3 -m pytest -q tests/unit/test_two_elements_with_one_key_are_two_builds.py`; the same test is red with the task opened by the key alone, and with the lane given by the key alone.

## Outcome (round 358, 2026-12-30)

A task is opened by key, action and element in both readers, and a lane belongs to a key and an element.

```text
$ python3 -m pytest -q tests/unit/test_two_elements_with_one_key_are_two_builds.py tests/unit/test_bst_log_converter.py
30 passed
```

| mutation | red (of 3) |
|---|---|
| the task is opened by the key alone | 3 |
| the lane is given by the key alone | 2 |
| the raw reader's start time is kept by the key alone | 1 |

The lines of the test are those of the build, with the times moved apart so that each element has its own.
**Not repaired:** the 4 stored captures; a new `bga` reads the log again only where the log was kept.
