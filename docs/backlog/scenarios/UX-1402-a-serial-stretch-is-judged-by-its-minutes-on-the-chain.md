# UX-1402: a serial stretch is judged by its minutes on the chain as well as its share

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R2, R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

On `783dba2b-cold-b4j4-45353008659`, bootstrap/gcc (43.6 min, the longest chain element) has 292 s at ≤1.25 cores, 13.9% of its
sampled span, under the 15% line, so `correlate` prints "nothing to gain from their parallelism"; gcc-stage1/2 at 19.6% get the line.

## Decomposition

Surface: `bga/correlate.py`'s serial-stretch line. Input classes: share over the line; share under it with ≥ 2 min on the chain; under both.

## Required Fix

The serial line also prints for a critical-path element with ≥ 2 min of serial stretch whatever its share, and "nothing to gain from
parallelism" is refused for it.

## Out of Scope

The 1.25-core line; the sampler.

## Acceptance Test

`bga correlate` on the capture above prints bootstrap/gcc's serial stretch (≈4.9 min); a synthetic guard holds the three classes and a
mutation removing the minutes gate reddens it.

## Outcome
