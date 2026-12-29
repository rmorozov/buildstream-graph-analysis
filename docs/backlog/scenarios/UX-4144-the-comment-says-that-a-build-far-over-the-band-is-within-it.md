# UX-4144: the comment says that a build far over the band is within it

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the rehearsal of `UX-4140`, 2026-12-28 | **Serves:** R4, R6 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

A build over the band passes where an earlier build of the band took as long (`UX-1323`). The comment then gives the band as the reason, with the two numbers that deny it on one page (`UX-4140`, review `0dfe9dce-slow100`):

```text
band from baseline 4 runs: 373.5s .. 457.3s
| Wall-clock regression | pass | +1047.8s (+256.5%) - within the band from baseline 4 runs |
```

The build took 1456.3 s. Seven of the 11 reviews that the band judged read so.

## Decomposition

surfaces: `bga/report/ci_comment.py` (the wall-clock row), `bga/report/text.py`
inputs: inside the band; over it and under the longest member; over both
track: judgement: how the row names the earlier build that excuses this one, after `UX-4160` has settled which may

## Required Fix

Where an earlier build and not the band is why the gate passes, the row says that: over the band, and which earlier build took as long.

## Out of Scope

Which build may excuse another (`UX-4160`).

## Acceptance Test

A build over the band and under its longest member gets a row that names that member and does not say "within the band". Mutation: the row asks the gate's answer alone.
