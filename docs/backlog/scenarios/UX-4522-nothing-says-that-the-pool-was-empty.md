# UX-4522: nothing says that the pool had no slot to lend for most of the build

**Priority:** Medium | **Status:** 🟡 In Progress | **Depends on:** — | **Found by:** reading `UX-4460`'s pool build again, 2026-12-30 | **Serves:** R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

The pool of round 360 stood at 0 slots for 9,250 of 11,011 s, because `--builders 4` on 4 cores leaves none. The report prints the elements that held slots longest, that waited longest, and how much rested, and never this. `tokens_starved_share` is 0.008: it counts an empty pool only while cores are idle.
So a user reads a build of 3.1 h "with the pool" and takes the pool for its reason.

## Decomposition

surfaces: `bga/correlate.py` (`compute_jobserver_block`), `bga/report/text.py`, `bga/schemas.py`, the page, `docs/guides/jobserver.md`
inputs: a series that starts at 0; one that is never 0; a gap in the ticks; a capture with no series
track: bounded: one figure and one line

## Required Fix

The report says for what share of the build the pool had no slot beside each builder's own job, and when that is most of it, why: the builders already fill the host.

## Out of Scope

What the pool should do about it.

## Acceptance Test

On round 360's `above-libxml2-pool` the line says 84%. On a build whose pool was never empty there is no line. Mutation: the time at 0 is counted as time at 1 (red).
