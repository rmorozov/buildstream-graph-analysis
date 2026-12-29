# UX-4182: a dispatched CI run tests nothing on Python 3.13, and says it passed

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the dispatched run 52314218013 on `bb0124fab`, for `UX-2412`'s last reading, 2026-12-28 | **Serves:** whoever merges a dependabot lock commit | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_pull_request_runs_the_newest_python_only.py`

## Motivation

`ci.yml` is dispatched for a dependabot lock commit, whose push starts no workflow (`UX-1383`). Its `test` job has one step for 3.13, on a push alone, and the plain step leaves 3.13 out. So on a dispatch
no step of that cell runs the suite, and the cell is green:

```text
test (3.13), job 161792748064     Test                                          skipped
                                  Test (with a coverage-derived touching map)   skipped
                                  Test (with a timing report)                   skipped
```

It was red here only for a step added to read the report, which was not there.

## Decomposition

surfaces: `.github/workflows/ci.yml` (`test`)
inputs: each Python on a push, a pull request and a dispatch
track: judgement: which step 3.13 runs on a dispatch

## Required Fix

On a dispatch 3.13 runs the suite, without the coverage.

## Out of Scope

The touching map, which a push alone adopts.

## Acceptance Test

For each event that is not a pull request, each Python of the matrix has exactly one step that runs `make test`, by the steps' own conditions. Mutation: the present ones.

## Outcome

```text
$ python3 -m pytest -q tests/unit/test_a_pull_request_runs_the_newest_python_only.py
6 passed in 8.94s
```

The plain step now leaves 3.13 out on a push alone, where that cell has its own step. The test reads the workflow's own events, a pull request apart, and each Python of their matrix:

```text
before   ('workflow_dispatch', '3.13', [])      1 failed, 5 passed
after    push and workflow_dispatch: one step for each of 3.11, 3.12, 3.13, 3.14; the coverage step on a push alone      6 passed
```

A dependency update's run now takes the suite on four Pythons, where it took three.

| mutation | reddened |
|---|---|
| the conditions as they were | the new test |
| the plain step takes 3.13 on a push too | the new test and the push cell's |
| the coverage step on a dispatch too | the new test |

**Not covered:** no dispatched run was started; the conditions are evaluated by the test's own reader of them.
