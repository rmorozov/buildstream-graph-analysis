# UX-2852: churn's "Edited often" names the element when the edits were in its include

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_churn_names_the_include_that_was_edited.py`

## Motivation

Over a year of freedesktop-sdk `bga churn` prints `bpf.bst` with 51 commits edited. Its own file was edited 3 times;
`elements/include/linux.yml`, which it includes, 49. A reader opens `bpf.bst` and finds nothing to split.

## Decomposition

surfaces: `bga/churn.py`'s top table and `churn/v1`
inputs: an element with its own edits, one whose include is edited, one include with many consumers
journey: where do rebuilds come from; beside `UX-1806`
gap: the row names the file that reacts, not the one that is edited

## Required Fix

The row says which include the commits edited when most were not in the element's own file.

## Out of Scope

Advice on splitting the include (`UX-1806`).

## Acceptance Test

In a repository with one include edited ten times the table names the include; dropping the cause reddens it.

## Outcome (round 264, 2026-12-23)

`churn/v1`'s element rows gain `edited_through`: the include or staged file most of the element's commits changed, with
their count, `null` where its own file has at least half. The table prints it after the element's name.

`python3 -m bga.cli churn /root/walk5/fdsdk`, a year of freedesktop-sdk, 2.9 s:

```text
commits edited   reach commits re-keyed  element
            51     256              272  components/_private/bpf.bst, 48 of them in elements/include/linux.yml
            17     759              134  components/_private/cmake-stage1.bst, 13 of them in elements/include/cmake-source.yml
            13     986              113  components/_private/python3-minimal.bst, 11 of them in elements/include/python3.yml
            14     754              147  components/expat.bst
```

Before, each row ended at the element's name.

`python3 -m pytest -q -n0 tests/unit/test_churn_names_the_include_that_was_edited.py` prints `2 passed`; under each
mutation:

| mutation | output |
|---|---|
| the cause is dropped from the row | 1 failed, 1 passed |
| an element edited in its own file names another | 1 failed, 1 passed |

Deviation: 48 and not the Motivation's 49; that count read git's log over the include alone, tree-wide commits too.

After review: the count held an entry per element and file. 1,000 elements over 1,000 files of one directory peaked at
166 MB and now stay under 5 MB (`test_many_owners_of_many_files_cost_one_entry_each`); 3,000 random histories agree.
