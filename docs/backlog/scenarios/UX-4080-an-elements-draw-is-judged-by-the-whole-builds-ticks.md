# UX-4080: whether an element drew on the pool is judged by the whole build's ticks

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-3943 | **Found by:** round 341's third attack, on the answer to Codex, 2026-12-27 | **Serves:** R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`jobserver_undrawn` (UX-3943) reads the pool's ticks as one figure for the whole build. Where they stop or slow under one element alone, a cargo that kept no count and drew its slots there reads "outside the pool" (on simulated ledgers):

```text
the ledger's rows end at 1,000 s, the cargo runs at 2,000 s of 3,600    20 of 20
ticks 2 s apart for the cargo's 100 s of 3,600                           5 of 200
ticks 4.5 s apart there                                                 15 of 200
ticks 1 s apart there                                                    0 of 200
```

The first needs a ledger that could not be written on (a full disk), the rest a starved controller. `gap_us` is 0 in all: it knows the time between ticks, not the time after the last.

## Decomposition

surfaces: `tools/jobserver/slots.py` (`_idle`), `bga/correlate.py` (`jobserver_undrawn`)
inputs: ticks that end early, begin late, or slow under one element; a capture without the figure
track: judgement: a figure for each element's time, or one for the worst stretch

## Required Fix

An element whose own time the ticks do not cover, or cover thinly, reads `null`, not "outside the pool".

## Out of Scope

A tool in step with the controller's clock (UX-3943's Outcome).

## Acceptance Test

The four ledgers above: no cargo reads "outside the pool". `components/ninja.bst` of run 52081362811 still does. Mutation: the whole build's figures alone decide (red).
