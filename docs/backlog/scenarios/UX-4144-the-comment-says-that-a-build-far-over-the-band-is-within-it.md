# UX-4144: the comment says that a build far over the band is within it

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the rehearsal of `UX-4140`, 2026-12-28 | **Serves:** R4, R6 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_review_is_judged_by_its_elements.py`

## Motivation

A build over the band passes where an earlier build of the band took as long (`UX-1323`). The comment then gives the band as the reason, with the two numbers that deny it on one page (`UX-4140`, review `0dfe9dce-slow100`):

```text
band from baseline 4 runs: 373.5s .. 457.3s
| Wall-clock regression | pass | +1047.8s (+256.5%) - within the band from baseline 4 runs |
```

The build took 1456.3 s. Seven of the 11 reviews that the band judged read so.

## Decision

```text
Route:     the row says where the total lies: under, within or over the band; over it and passing, it names the longest earlier build
Rejected:  the word "outside" without the build: the reader sees `pass` and a number over the band, and not why
```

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

## Outcome (round 347, 2026-12-29)

A band of 98 to 102 s with one earlier build of 300 s that built another element, and a build of 250 s:

```text
before   | Wall-clock regression | pass | +150.0s (+150.0%) — within the band from baseline 5 runs |
after    | Wall-clock regression | pass | +150.0s (+150.0%) — passes because the earlier build `20260905T000000Z` took 300.0s; it is over the band from baseline 5 runs |
```

A total under the band says "under"; without a band the fixed 1% rule's words are as they were.

**Mutations:**

```text
the row asks the gate's answer alone      1 failed   a total under the band is within it      1 failed
```

**Deviation:** `bga/report/text.py` has no such row and is unchanged.
