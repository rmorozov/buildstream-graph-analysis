# UX-2922: the page finds its own verdicts disagreeing and says so only in its sixth chapter

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R1, R4 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

On page N "What did not add up?" lists three disagreements, all about capacity, which is what the decision rests on.
The first screen says "high confidence · 100% task coverage" and does not mention them. The rows print payload keys:
"headline.diagnosis reads capacity_bound; capacity_verdict reads capacity matched demand, checks ran" (styleguide §4g).
One of the three is `UX-1268`'s pair: the capacity section still answers "Capacity matched demand".

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: `bga/consistency.py`'s detail text, the "What this run supports" line
inputs: no disagreement, one that involves the diagnosis, one that does not
journey: can I act on this
gap: the check runs and its result does not reach the reader it protects

## Required Fix

A disagreement that involves the diagnosis or the recommendation is named beside the confidence line with a link, and
its sentence uses the sections' reader names.

## Out of Scope

Which of the disagreeing verdicts is right.

## Acceptance Test

On the core-bound page the evidence line counts and links the disagreements and no visible text there holds a payload
key; dropping the count reddens it.
