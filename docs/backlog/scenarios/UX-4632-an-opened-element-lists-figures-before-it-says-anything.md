# UX-4632: an opened element lists figures before it says anything

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4627 | **Found by:** the eighth review of the two-plane page, 2026-12-31, chosen by the owner | **Serves:** R1, R3 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_fix_says_why_it_is_slow.py`

## Motivation

An opened element gives its advice in the analyzer's words, the titles of its findings, six figures, four buttons and four folds. What it spent its time on is in the third fold.

## Decomposition

surfaces: `elementSection` in `bga/viewer/element.js`, `bga/viewer/style.css`, styleguide §3q and §3t
inputs: an element that waited for a core, one that did not, one whose wait was not read; one with no Plane 2; one program and forty; advice the drawings state and other advice; paper; 390 px
track: mechanical

## Required Fix

In `bga/viewer/element.js` a card opens on what its processes ran and waited, as a sentence and a bar, then its four costliest programs, then one line of figures; everything else is in two folds, *Connections* and *All figures*.

## Out of Scope

What the advice says, and the element table.

## Acceptance Test

`tests/unit/test_a_fix_says_why_it_is_slow.py`: the bar and the programs are the published figures, and every figure is in the fold. Mutation: the two parts of the bar swapped.

## Outcome (round 374, 2026-12-31) — 🟢 Done

How: `python3 -m tools.bga_view RUN --export page.html` on round 373's page and on this change. The build is `fdsdk@798668ba` of round 352, 131
elements built, a copy of which the tree does not carry.

```text
fdsdk@798668ba, an opened element             before    after
folds between a reader and what ran              3        0
folds                                            4        2
```

git opens on *9,060 of its 9,081 processes ran for 30.6 min of CPU and waited 1 h 4 min for a free core. It needs less CPU work or more cores, not another recipe*, then
lto1, 74.6% of its CPU in 578 runs.

| mutation | reddened |
|---|---|
| the two parts of the bar are swapped | `test_a_fix_says_why_it_is_slow.py`, what it ran and waited |
| a bar where the wait was not read | the same |
| the sentence loses the advice | the same |
| the advice says it twice | the same |
| the first program is said twice | `test_a_fix_says_why_it_is_slow.py`, its costliest programs |
| programs in no order | the same |
| the count of the programs not shown | the same |
| the figures nobody decides by are lost | `test_a_fix_says_why_it_is_slow.py`, one line and two folds |
| the figures a reader decides by are lost | the same |
| the link to the findings opens nothing | the same |
| the largest memory is lost | the same |
| the CPU of every process, beside the wait of some | `test_a_fix_says_why_it_is_slow.py`, what it ran and waited |
| the processes whose wait was not read are not counted | the same |

*The figures nobody decides by are lost* passed the first form of the guard, which looked for two of the others. It looks for `cpu_coverage` and
`saving_share` now.

The review found the first form comparing the wait with the CPU of every process, while the wait is read for some of them only. The CPU is
`runq_cpu_us` now, and the sentence counts the processes when any had no reading.

**Deviation from the Required Fix:** none.
