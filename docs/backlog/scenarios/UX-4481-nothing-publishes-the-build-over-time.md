# UX-4481: `analyze/v7` says how long everything took and never when

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the design review of the two-plane page, 2026-12-30, chosen by the owner | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_build_is_drawn_over_time.py`
**Raises:** `bga/analyzer.py`, `bga/ingest/models.py`, `bga/report/json.py`, `bga/schemas.py`, `tools/bga_view.py` - a published key has its field, its stage, its schema and its writer; the budget's line is `UX-4483`'s.

## Motivation

"Was the machine full while the critical path ran" needs what ran when. The document has each element's duration and the
host's busy cores as percentiles and as its 40 worst windows. Neither has a place on a common axis, so no reader of the
document can draw or check it.

## Decomposition

surfaces: `bga/utilisation/over_time.py`, `bga/analyzer.py`, `bga/report/json.py`, `bga/schemas.py`, `docs/guides/json-contracts.md`
inputs: a host series, none, one that ends early; a fetch beside a build; a cached element on the path; a run that built nothing
track: judgement

## Required Fix

`bga/schemas.py` gains `build_over_time`: elements building and cores busy in 240 equal steps of the time tasks ran, their means,
and the critical path's builds with their starts. An optional key, so the version stays.

## Out of Scope

A series for each element, and memory or disk over time. The terminal report.

## Acceptance Test

`tests/unit/test_the_build_is_drawn_over_time.py`: constructed tasks and samples give the steps, the gaps and the starts by hand. Mutation: a fetch counted as a build.

## Outcome (round 361, 2026-12-30) — 🟢 Done

```text
$ python3 -m bga.cli analyze <131-element capture> --format json     build_over_time   5,247 B    elements 3.20 of 4, cores 3.78 of 4
$ python3 -m bga.cli analyze <43-element capture> --format json      build_over_time   4,027 B    elements 2.14 of 4, cores 3.58 of 4
```

The mean of elements building is `occupancy.average_concurrency` on both (3.2047 on the first), where nothing was fetched.

| mutation | reddened |
|---|---|
| a fetch counted as a build | `test_builds_are_counted_and_a_fetch_is_not` |
| an uncovered step reads 0 | `test_a_step_no_sample_covers_is_null_and_not_idle` |
| the chain in another order | `test_the_chain_stands_where_it_was_built` |

**Deviation from the Required Fix:** none.
