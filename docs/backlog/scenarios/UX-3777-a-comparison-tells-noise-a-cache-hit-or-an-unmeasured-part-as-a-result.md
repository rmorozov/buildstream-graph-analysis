# UX-3777: a comparison tells noise, a cache hit or an unmeasured part as a result

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · wrong-figure

**Guard:** none — open, no guard named yet

## Motivation

After a machine-wide slowdown `compare` sends the reader to an element that did not grow, and beside an incremental run it says that elements "disappeared" when they came from the cache. Both are ordinary pairs of runs and both answers are wrong, so the row is High by `UX-3751`'s bar. A build with nothing traced also reads a CPU floor of 0.

The lines that wait with it: `dev_lows.py --group report wrong-figure`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-2908`](UX-2908-a-uniform-slowdown-makes-compare-name-a-blast-step-on-noise.md) a uniform slowdown makes `compare` name a blast step on noise. *Filed after 2026-12-13, not run again.*
- [`UX-3724`](UX-3724-compare-says-a-cached-element-disappeared.md) `bga compare` says an element served from the cache disappeared. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `bga/compare.py`, `bga/next_steps.py`, `bga/floors/cpu.py`, `bga/producer.py`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

What was not measured is said to be not measured; what lies inside the noise band is not named as a cause.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

The uniform x1.3 pair names no element; a pair with one cached and one removed element reads one of each; an untraced run has no CPU floor. Mutation: the noise band not asked.
