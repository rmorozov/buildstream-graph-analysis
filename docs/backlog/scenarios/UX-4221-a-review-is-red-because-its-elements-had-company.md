# UX-4221: a review is red because its elements built beside more others than usual

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-4143 | **Found by:** the second rehearsal, `UX-4220`, 2026-12-29 | **Serves:** R4, R6 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`UX-4143` compares each element's wall time with its own history. That time also depends on how many elements build beside it. In a review that differs from build to build, so 2 of the 9 judged unslowed reviews of
[round 348](../../audits/round-348.md) are red, and with series 1 2 of 24, where the bar is 1 in 20. In `58cdabf4`, `gtk3` took x1.54 beside 2.6 elements on average, where it usually has 1.4 to 1.8.

The capture knows each element's CPU seconds, which do not depend on the company. The same rule fed with them:

```text
$ python3 docs/audits/data/round-348/by_cpu.py
                       wall             CPU
history, series 1      0.76 to 1.13     0.97 to 1.06
history, series 2      0.83 to 1.30     0.98 to 1.06
unslowed, both         0.76 to 1.23     0.98 to 1.03
slowed by 50%+, both   1.25 to 1.84     1.18 to 1.40
```

The first 5% step over the worst history build of series 1 is 1.10: 0 of 24 false alarms and 9 of 9 caught.

## Decomposition

surfaces: `bga/by_element.py`, `bga/compare.py`, `bga/report/ci_comment.py`, `bga/report/text.py`, `bga/schemas.py`, `docs/guides/pilot.md`
inputs: a class with CPU times, one without (Plane 2 off, or bundles of an older `bga`), a mix of both; an element slowed by computing, by waiting; an element the hook saw only in part
track: judgement: what fails a job where CPU time and wall time disagree

## Required Fix

The element gate judges by CPU time where the build and enough of its history have it, with a limit set for CPU time, and says which of the two it judged by. Kept bundles hold what the capture measured, so a class needs no new captures. An element that is
slower by the clock and not in CPU time is still named, because waiting is invisible in CPU time.

## Out of Scope

The total, which judges a class that builds one set. Every element slower at once: that is the machine to this rule in CPU time too.

## Acceptance Test

On the stored captures of rounds 344 and 348, by the kit's own command: at most 1 of the 24 judged unslowed reviews is red and each of the 9 slowed ones is. A class without CPU times gets today's verdict. Mutation: wall time fed to the CPU limit (red on `58cdabf4`).
