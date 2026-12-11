# UX-2143: what the memory gate does for a joined element whose peak is unsettled

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2140 | **Found by:** UX-2016's Decision (round 217, 2026-12-11) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** none — open; conditional on UX-2140's reading

## Motivation

In UX-2016's auto16 repro `rss_unsettled` held 384 ticks, all in the giant's configure (busy ~1, no demand), and 1 in its
compile, so it cost nothing there. On a graph where a joined element compiles while its peak is still unsettled, the
gate would hold every `own_demand` add (cold gate: 0->0, `rss_unsettled` x39). Open only if UX-2140's x64 reading shows
`rss_unsettled` holds during the giant's compile.

## Decomposition

surfaces: `tools/jobserver/memory.py` (`MemoryGate.withhold`)
guards: a cold-gate case with demand
gap: an unsettled peak holds every add, with or without memory pressure
track: judgement — what an unmeasured peak may be lent

## Required Fix

Decide what the gate lends a joined element with no settled peak while MemAvailable is ample, without reopening the
UX-1134 out-of-memory class.

## Out of Scope

The CPU rule (`UX-2140`).

## Acceptance Test

UX-2140's x64 reading of `rss_unsettled` during the compile, pasted; if it is 0, close as not needed.

## Outcome
