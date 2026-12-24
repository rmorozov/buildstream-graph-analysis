# UX-3042: a tuned memory size has to be typed again for every build

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-3041 | **Found by:** the owner (round 273) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The owner's third layer, 2026-12-23: a profile tuned on history, beside a good enough starting point. `UX-3041` gives the numbers;
each capture still needs them typed, and a full build and an incremental one need different ones.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py` (the flag and the profile file), `tools/jobserver/memory.py` (`slot_bytes`)
guards: a profile is read only when asked for; a build that disagrees with it is never widened
gap: the numbers have no file and no reader
track: judgement

## Required Fix

A flag, off by default, writes a profile after a capture and reads it before the next, one for full builds and one for incremental.
It keeps the rows of each element, not one ceiling for the build: the pool opens at `UX-3041`'s advice and is read again from the
elements that have not ended, so it widens as the heavy ones finish. The architect's model of
165 builds (`sim2.py`, on an earlier form of the advice): none killed, and 1.23 times the default's time at the median where the default
lives, for 1.33 with one ceiling. Rows of the running elements alone were killed in 7 of 109.
What proves that an element ended is open: a pid that is gone may only be between two sandboxes.
Once a job passes the profile's sizes the pool keeps its ceiling and does not widen, and the ledger says so. Going back to `UX-2667`'s
cap, as first filed, would widen it on a sign of danger.

## Out of Scope

Turning it on by default.

## Acceptance Test

With no flag, no file is read or written. With it, a build that follows the profile keeps the advised width, and one with a
job past it is never given a wider pool for it (container).
