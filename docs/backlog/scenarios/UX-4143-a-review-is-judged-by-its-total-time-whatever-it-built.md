# UX-4143: a review is judged by its total time, whatever it built

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the rehearsal of `UX-4140`, 2026-12-28 | **Serves:** R4, R6 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

The band is made of the totals of earlier builds of the class. A review builds what its change re-keys, 4 to 93 elements on the freedesktop-sdk series of `UX-4140`, so the totals run from 228 s to 4700 s with nothing wrong. A gate on them is
either blind or false. Three of the six changes slowed by 50% or more passed, one of them from 717 s to 1456 s: an earlier wide build had taken longer. The first form of `UX-4160` (PR 588 at 80883c5ea) caught that one, and failed four unslowed reviews that built more than the band's members.

Each element against its own earlier times does separate them. `docs/audits/data/round-344/by_element.py` takes the usual time of each element from the 15 finished history builds, takes the machine's speed as the median ratio of the elements, so
all five CPU models count, and divides the build work by what that predicts:

```text
15 unslowed reviews                       0.76 to 1.08
slowed by 10%                             0.98
slowed by 50%                             1.25, 1.28, 1.45
slowed by 100%                            1.54, 1.57, 1.84
one of 4 elements, 2 with a history       not judged
```

A limit between 1.1 and 1.2 has no false alarm here and catches each slowdown of 50% and more. It was read off the same builds, so it is a direction and not yet a measured rate. `bga` has the parts: `bga/shift.py` judges the re-keyed elements against the
unchanged ones, but in one pair and not over a history (`UX-3425`).

## Decomposition

surfaces: `bga/compare.py`, `bga/shift.py`, `bga/counted.py`, `bga/cli.py`, `bga/report/ci_comment.py`, `examples/ci/bga-pilot.sh`, the guides
inputs: every element with a history; some; under three; a machine twice as slow; most elements slowed together; one slow element among many
track: judgement: the limit, the fewest elements, whether it is a new flag beside `--band-from-class`, and what is said where it does not judge

## Required Fix

A build of a class whose builds differ in what they build is judged by the time of each element it built against that element's own history. Its limit comes from builds that did not set it.

## Out of Scope

The order in which elements ran, and waits: this reads work and not wall time. A slowdown of every element at once, which it cannot tell from a slower machine.

## Acceptance Test

On the captures of this round: no unslowed review fails, each one slowed by 50% or more does. On a second series, which did not set the limit: the same count, printed. Mutation: the machine's speed is taken as 1.
