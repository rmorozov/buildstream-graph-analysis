# UX-2850: `bga compare` calls an even slowdown on one CPU model a regression

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_even_slowdown_on_one_host_is_not_a_regression.py`

## Motivation

Two freedesktop-sdk captures on the same CPU model read "REGRESSED +6.0%". The median element ratio is ×1.050; 15
elements grew and 2 shrank. That is a slower machine or a busier neighbour, the case `UX-1579` made "NO CHANGE BEYOND
HOST SPEED", but only where the two host classes differ. Shared runners of one model differ by more than this: the
project's own container drifted by 20% within a day.

## Decomposition

surfaces: `bga/compare.py`'s verdict
inputs: one model with an even shift, one with a few elements slower, two models, fewer than ten common elements
journey: did my change make it slower; extends `UX-1579`
gap: the machine's speed is taken out only when the machine's name changed

## Required Fix

The verdict says how much of the change is the median shift on any pair of hosts. On one host class an even shift is
named as such and is not called an improvement or a regression by the total alone; the gate's exit status says which
rule it used.

## Out of Scope

A change that slows every element alike, a compiler flag for one, looks the same. The line says so, and `UX-1754`
holds the documentation.

## Acceptance Test

An even ×1.05 on one host class does not read REGRESSED; one element ×2 among even ones does. Restoring the host-class
condition reddens the first.

## Outcome (round 264, 2026-12-23)

On one host class the shift is read over the slowest elements that together hold nine tenths of the time, and counts
where nine tenths of them moved the build's way, over at least ten common elements. A total that sits where their median
puts it reads "no change beyond host speed", and the line says that a compiler flag looks the same. A regression beyond
the shift says how much of it the shift is. The gate's exit status is unchanged; its message now names its rule.

`python3 -m bga.cli compare /root/walk5/F/run /root/walk5/E/run`, two freedesktop-sdk captures on one CPU model:

```text
before  Verdict: REGRESSED  (total duration +184.87s, +6.0%, 3057.98s -> 3242.85s)
after   Verdict: NO CHANGE BEYOND HOST SPEED
          every slow element moved alike: total x1.060, median of the 6 that hold the time x1.054 - a slower machine or
          a busier neighbour does that, and so does a change that reaches every element, a compiler flag for one
```

`python3 -m pytest -q -n0 tests/unit/test_an_even_slowdown_on_one_host_is_not_a_regression.py` prints `7 passed`; under
each mutation:

| mutation | output |
|---|---|
| the rule asks for two host classes again | 3 failed, 4 passed |
| elements that moved both ways count as a shift | 1 failed, 6 passed |
| fewer than ten common elements are enough | 1 failed, 6 passed |
| one host class is told "the hosts differ" | 2 failed, 5 passed |
| the gate does not name its rule | 1 failed, 6 passed |

Deviation: the published `median_ratio` is x1.050 here, one point under the total, because short elements read ×1.000.
`even_shift_ratio` leaves them out; the rule across two hosts keeps `median_ratio`.
