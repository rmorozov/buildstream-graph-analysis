# UX-2279: a modelled step declares its peak rss so memory-bound topologies reach the MemoryGate

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2275 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route, deferred) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `lab` · ours

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Deferred from UX-2270's Decision v4.3: modelled memory: a declared peak rss per step reaches the MemoryGate through a proc view keyed by SO_PEERCRED pids, so memory-bound topologies (examples/16's shape) reach the gate's withholds; time dilation is cut from it.

## Decomposition

surfaces: tools/vcpu/ (after UX-2275)
guards: none yet
gap: the lab cannot run this case
track: an architect shapes it once UX-2275 lands

## Required Fix

An architect's Decision for this row, attacked by the breaker before it is built (UX-1904).

## Out of Scope

Speed claims and calibration to a real host (UX-2270).

## Acceptance Test

The Decision names Files, a Guard, a Mutation and a `Proof:`; `dev_breaker_due.py --design` passes on this file.
