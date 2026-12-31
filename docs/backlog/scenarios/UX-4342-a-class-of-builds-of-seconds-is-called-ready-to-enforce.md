# UX-4342: a class whose builds take seconds is called ready to enforce, and fails with nothing slowed

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** walk seed 14, finding 3 (2026-12-30) | **Serves:** R4 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_pilots_files_say_whether_it_can_be_enforced.py`

**Raises:** `bga/pilot_results.py`: the limit and its sentence.

## Motivation

The pilot kit on a project whose builds take 8 s, each building the same six elements on one idle host. Two builds of 17 judged were red with nothing slowed:

```text
build 11   exit 5   dispatch occupancy fell 10.0pp (82.5% -> 72.6%), beyond the default 5.0pp       8.4 s -> 8.8 s
build 16   exit 4   +0.9 s (+11.2%), outside the band of 10 builds, 7.9 .. 9.0 s; elements x1.00
$ bga pilot-results bga-pilot-kept
  can enforce  yes: each of the last 10 captured builds was judged by the class's own history
```

The 5 points of occupancy were read on builds of 24 to 40 s (`UX-39`), and the figures of `pilot.md` on builds of minutes to hours. BuildStream's own start is about 1.8 s of these 8.

## Decision

```text
Route:     `bga pilot-results` calls a class ready only where the middle time of its last 10 builds is 30 s or more; `pilot.md` says why. No verdict changes
Rejected:  a second allowed in the total and the efficiency gate: 5 points were fitted on builds of 24 to 40 s, and a second there is a real 3%
```

## Required Fix

`bga pilot-results` says that a class's builds are too short for the total and the efficiency gate to be enforced, or those gates allow for a second; `pilot.md` says which.

## Out of Scope

The element gate, which passed both.

## Acceptance Test

The two builds above, or a store with their times, are not red, or their class is not called ready; a build of the same class slowed by half still fails. Mutation: the floor removed.

## Outcome (round 367, 2026-12-30)

**The gap and the close**, a store with the walk's times, ten builds of 8 s that the class's history judged:

```text
before   can enforce  yes: each of the last 10 captured builds was judged by the class's own history
after    can enforce  no: its builds take 8 s, and under 30 s a second that comes and goes fails the total or the efficiency gate with nothing slowed
```

A class of 30 s and one with six builds of 40 s in ten still read `yes`. The gates are untouched, so a build slowed by half fails as before.

**Mutation:** the limit taken out, 3 failed of 33.

**Deviation:** the kit still fails such a build where `PILOT_ENFORCE=on` is set against this answer.
