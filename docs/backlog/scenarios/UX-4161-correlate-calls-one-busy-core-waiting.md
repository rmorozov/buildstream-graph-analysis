# UX-4161: `bga correlate` says "waiting, not computing" of an element that keeps one core busy

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** walk seed 13, finding 3 (2026-12-28) | **Serves:** R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`bga correlate` on a real capture: "lib-c.bst ... runs at only 1.13 cores busy - it is waiting, not computing, despite asking for -j4". The element runs one shell loop, and the
next line of the same report gives it 12.2 CPU seconds in `sh`. It computes on one core and nothing in it is parallel, so a reader looks for a wait that is not there.

## Decomposition

surfaces: `bga/correlate.py` (`_low_cores_step`, the step of 1398), `bga/findings.py`, `bga/provenance.py`
inputs: well under one core busy; about one core, one process; about one core, a wide make behind a serial step

## Required Fix

An element at about one busy core is called serial, with the process that holds the core; "waiting" is kept for one that uses less than a core.

## Out of Scope

The pinned and the starved step, which have their own words.

## Acceptance Test

A capture whose element burns one core in one process does not read "waiting"; one that sleeps does (container).
