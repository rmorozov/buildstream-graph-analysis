# UX-4280: an element that used to take under 2 s is neither judged nor named, however long it takes now

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 351, reading `judge` for `UX-4221`, 2026-12-29 | **Serves:** R4, R6 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`bga/by_element.py` leaves an element out of a build where it took under 2 s, because the log keeps whole seconds. It leaves it out of the history too, so an element that took 1 s in each of 10 builds and takes 90 s now counts as one that was never built before:

```text
$ python3 -c "
from bga import by_element as b
S = 10**6; usual = {'a': 60*S, 'b': 50*S, 'c': 40*S, 'd': 30*S}
found = b.judge({**usual, 's': 90*S}, [{**usual, 's': S}] * 10)
print(found['verdict_kind'], found['ratio'], found['built_n'], found['judged_n'], b.lines(found))"
no_significant_change 1.0 5 4 []
```

The build took half as long again and the comment says only that 4 of 5 elements have earlier times. It is so by the clock and by CPU time. By CPU time more elements are that short: those that mostly wait or unpack.

## Decomposition

surfaces: `bga/by_element.py`
inputs: an element under 2 s before and over it now, by either time; one under 2 s in some builds only; one new in the project; a build of many such elements
track: judgement: the floor under a usual time

## Required Fix

An element that takes 2 s or more now is judged by its earlier times, short ones too, with a floor under its usual time so that whole seconds do not decide.

## Out of Scope

An element that takes under 2 s now.

## Acceptance Test

The case above names `s`. On the bundles of rounds 344 and 348 (`docs/audits/data/round-351/verdicts.py`) no unslowed review turns red and each slowed one stays red. Mutation: the 2 s asked of the history again (red).
