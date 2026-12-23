# UX-3042: a tuned memory size has to be typed again for every build

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-3041 | **Found by:** the owner (round 273) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The owner's third layer, 2026-12-23: a profile tuned on history, beside a good enough starting point. `UX-3041` gives the numbers;
each capture still needs them typed, and a full build and an incremental one need different ones.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py` (the flag and the profile file), `tools/jobserver/memory.py` (`slot_bytes`)
guards: a profile is read only when asked for; a build that disagrees with it goes back to `UX-2667`'s cap
gap: the numbers have no file and no reader
track: judgement

## Required Fix

A flag, off by default, writes a profile after a capture and reads it before the next, one for full builds and one for incremental.
The gate goes back to `UX-2667`'s cap for the rest of the build once a job passes the profile's sizes, and the ledger says so.

## Out of Scope

Turning it on by default.

## Acceptance Test

With no flag, no file is read or written. With it, a build that follows the profile keeps the advised width, and one with a
job past it ends as with `UX-2667`'s cap (container).
