# UX-4684: the first screen says too much work and too little of the same time

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** walk seed 15, finding 2, 2027-01-01 | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

The page of a build of 24 s on 4 cores:

```text
first screen   The 4 cores had more work than they could run for 100.0% of the sampled build.
the machine    3.3 of 4 cores were busy on average, and a core stood idle with work to do for 35.2%
```

The first sentence reads the one-minute load average, which still holds what ran before the build. On 20 captures of 22 to 59 minutes the two shares are of the same time for 5% to 19% of the build; on a build of seconds, or on a host that was busy before, for most of it.

## Decomposition

surfaces: `bga/utilisation/envelope.py`, `bga/viewer/part_first.js`, `bga/findings.py`
inputs: a build shorter than a minute, one of half an hour, one on a host that was busy before it, a capture without per-core samples
track: judgement

## Required Fix

A stretch in which a core stood idle is not called one with more work than the cores could run, or the sentence says that the figure is the load of the last minute.

## Out of Scope

The load average as a figure of its own.

## Acceptance Test

On a run whose samples hold both a load over the cores and an idle core, the page states one of the two for that time. Mutation: the two shares read apart again.
