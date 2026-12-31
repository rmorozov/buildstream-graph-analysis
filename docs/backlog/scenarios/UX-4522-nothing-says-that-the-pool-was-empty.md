# UX-4522: nothing says that the pool had no slot to lend for most of the build

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** reading `UX-4460`'s pool build again, 2026-12-30 | **Serves:** R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_empty_pool_is_said.py`

**Raises:** `bga/correlate.py`, `bga/report/text.py`, `bga/schemas.py`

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

## Outcome (round 364, 2026-12-30) — 🟢 Done

**Premise:** held. Three keys and one line. `pool_empty_share` is the time at 0 over the controller's time, first tick to last, from `jobserver_pool_series`; `pool_opened_with` is the seed.

```text
  The pool had no slot, free or lent, for 84% of the build. It opened with none: the builders are no fewer than the CPUs, and each one's own job takes one.
```

The line comes at half of the build or more; under that the rows say who was lent a slot. A capture with a fixed pool samples no width and reads `null`.

| mutation | red (of 8) |
|---|---|
| time at 1 counted for time at 0 | 4 |
| points counted, not time | 3 |
| the line at 40% | 2 |
| "opened with none" said of a pool that opened with slots | 1 |

**Deviation:** a review showed that a pool opens empty for four reasons, not one: as many builders as CPUs, a project's `max-jobs` of 1, a memory limit, a typed 0. The capture records which (`jobserver_seed_bound`), so `pool_opening_bound` carries it and the line says that one; where it is missing, no reason. Taking `cores` for a missing one reddens 1 of 13.
