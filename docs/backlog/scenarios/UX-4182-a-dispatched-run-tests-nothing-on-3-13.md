# UX-4182: a dispatched CI run tests nothing on Python 3.13, and says it passed

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the dispatched run 52314218013 on `bb0124fab`, for `UX-2412`'s last reading, 2026-12-28 | **Serves:** whoever merges a dependabot lock commit | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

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
