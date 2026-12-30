# UX-4280: an element that used to take under 2 s is neither judged nor named, however long it takes now

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 351, reading `judge` for `UX-4221`, 2026-12-29 | **Serves:** R4, R6 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_short_element_is_judged_by_its_earlier_times.py`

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

## Decision

```text
Route:     an element that takes 2 s or more now is judged by the median of all its earlier times, short ones too, and that median counts as 2 s
           where it is less. Only elements that usually take 2 s or more tell the machine's speed, and it takes three of them to judge
           the comment says "usually 2 s or less" and no ratio, for a ratio to the floor is no measurement
Rejected:  keep the short times out of the sum and only name the element: a build that takes half as long again would pass
```

## Required Fix

An element that takes 2 s or more now is judged by its earlier times, short ones too, with a floor under its usual time so that whole seconds do not decide.

## Out of Scope

An element that takes under 2 s now.

## Acceptance Test

The case above names `s`. On the bundles of rounds 344 and 348 (`docs/audits/data/round-351/verdicts.py`) no unslowed review turns red and each slowed one stays red. Mutation: the 2 s asked of the history again (red).

## Outcome (round 356, 2026-12-30)

**The case of the Motivation** now:

```text
$ python3 -c "(the same)"
regressed 1.4835164835164836 5 5 ['Slower: `s` 90.0s, usually 2 s or less']
```

**On the bundles** of rounds 344, 348 and 352 each of the 110 builds read, those built just before a slowdown among them, has the exit code, the ratio and the gates it had (`verdicts.py` of round 352, its first 13 columns, `diff` empty): no unslowed review is red and each slowed one is as it was. No element there went from under 2 s to 5 s over it, so the new sentence is seen in the guard alone.

**Mutations**, each alone, over the round's guards and four older ones:

```text
2 s are asked of the history again         9 failed   no floor under the usual time              2 failed
short ones tell the machine's speed        3 failed   the machine is left out of a short time    1 failed
CPU times ask for 2 s by the clock         1 failed   the floor is given as the usual time       6 failed
```

**Deviation:** none.
