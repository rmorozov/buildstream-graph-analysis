# UX-2850: `bga compare` calls an even slowdown on one CPU model a regression

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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
