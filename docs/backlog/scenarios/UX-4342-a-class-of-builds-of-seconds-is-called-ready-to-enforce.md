# UX-4342: a class whose builds take seconds is called ready to enforce, and fails with nothing slowed

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** walk seed 14, finding 3 (2026-12-30) | **Serves:** R4 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

The pilot kit on a project whose builds take 8 s, each building the same six elements on one idle host. Two builds of 17 judged were red with nothing slowed:

```text
build 11   exit 5   dispatch occupancy fell 10.0pp (82.5% -> 72.6%), beyond the default 5.0pp       8.4 s -> 8.8 s
build 16   exit 4   +0.9 s (+11.2%), outside the band of 10 builds, 7.9 .. 9.0 s; elements x1.00
$ bga pilot-results bga-pilot-kept
  can enforce  yes: each of the last 10 captured builds was judged by the class's own history
```

The 5 points of occupancy were read on builds of 24 to 40 s (`UX-39`), and the figures of `pilot.md` on builds of minutes to hours. BuildStream's own start is about 1.8 s of these 8.

## Required Fix

`bga pilot-results` says that a class's builds are too short for the total and the efficiency gate to be enforced, or those gates allow for a second; `pilot.md` says which.

## Out of Scope

The element gate, which passed both.

## Acceptance Test

The two builds above, or a store with their times, are not red, or their class is not called ready; a build of the same class slowed by half still fails. Mutation: the floor removed.
