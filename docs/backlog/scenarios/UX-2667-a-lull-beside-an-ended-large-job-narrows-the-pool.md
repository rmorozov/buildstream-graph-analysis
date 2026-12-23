# UX-2667: a lull beside an ended large job narrows the pool until its element ends

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-2610`'s breaker pass 6 (round 249) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

While few elements are ready, tokens stand unread, and the memory gate takes them on its sum: the largest job of any live
element, though it has ended, times the pool. The pool stays there until that element ends. Main and `UX-2610`'s gate do
the same. 118 GiB, 16 builders, a live element whose one 16 GiB job is over, 40 s lulls every 4 min (the breaker's
`brk6/b_builds.py`, on the project drive under `memory-limit-round-249/drivers/`; the real `PoolController`, scripted
`/proc`, 25 min):

```text
main   no lull 16.0 builds, 1182 elements    lulls 5.4 in the last 5 min, 470 elements
main   the same, a 30 GiB job                lulls 1.9, 242 elements
```

With `UX-2610`'s gate a real shortage does it too: 60 s of one, and the same build keeps 6 of 16 builds, 1 beside a 45
GiB job, until that element ends; main never shrank there.

## Decomposition

surfaces: `tools/jobserver/memory.py` (`over`, `withhold`)
guards: a lull beside an ended large job, then all ready; `UX-1134`'s wide phase after one compile still drained
gap: the gate cannot tell a link that ran once from the first of many compiles
track: after round 249

## Attacks

Round 261 built one route and its breaker killed it before the merge; nothing landed. The route: a job past 3 GiB that no tick
saw run for a minute stands for the most of them its element ran at once, one for each element live since then and one in
reserve, not for every slot. It gave back the builds above (471 to 1046 elements beside a 16 GiB job) and got builds killed
that main brings through:

| # | input | main | the route |
|---|---|---|---|
| 1 High | one element runs two 6 GiB jobs alone; 5 min later its make goes wide with them. 58 GiB / 16 | pool 7, 16.2 GiB free | pool 14, OOM at 468 s |
| 2 High | the large job runs alone, then builds turn over and 20 of 32 compile one 6 GiB job each. 118 GiB | pool 17, 10 GiB free | pool 31, OOM at 233 s |
| 3 High | 8 at once, then the element's second sandbox starts 1 s after the first ends. 58 GiB | pool 7 | pool 14, OOM at 708 s |
| 4 High | a 5 GiB job with no END line, lulls, 28 GiB | 964 builds | 545 builds |

3 and 4 are slips of the prototype. 1 and 2 are not: they are the route. What an element ran does not bound what it, or one
that joined later, runs next, and an unread token is one its make can take at once. `UX-2610`'s passes 5 to 8 met the same wall
from three other sides. A next route needs a signal of what is about to run (the plan's peak per element, `UX-850`), not another
reading of what ran. The patch, its guard and the breaker's drivers: `/mnt/project-files/lane-p-round-261/memory-gate/`.

## Required Fix

Decide what tells the two apart: how many jobs of that size an element has shown, or the return of a drained token while
builds wait. Passes 5 to 8 of `UX-2610` are the cases it must not reopen:
a count of what was taken, and the number of builds that run, both failed.

## Out of Scope

Held tokens, which already go only when memory is short.

## Acceptance Test

The case above ends at 16 builds, and `UX-2610`'s case G still drains to 8 (container).
