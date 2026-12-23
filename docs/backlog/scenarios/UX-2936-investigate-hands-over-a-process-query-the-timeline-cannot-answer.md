# UX-2936: Investigate hands over a process query the timeline cannot answer

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the `bga view` design review, round 266, on Perfetto's released UI, 2026-12-23 | **Serves:** R2 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_page_says_it_in_the_readers_words.py`

## Motivation

Perfetto UI v60.0, served under `https://ui.perfetto.dev` from its public bucket, on three runs with a Plane 2 report:

```text
S   plane2.log.gz kept    element-commands     rows, the element's processes
N   plane2.json alone     element-commands     "Query returned no rows"
F   plane2.json alone     cost-by-executable   "Query returned no rows"
```

The native slices are drawn from the raw log, and `bga view` builds the timeline without them where it was not kept. The page has
Plane 2, so it offers the process queries and says "paste the query below".

## Decomposition

surfaces: the Investigate button, the question library, `run.json`'s description of the trace
inputs: the raw log kept, dropped, no Plane 2; served and exported
journey: open the timeline on a finding
gap: whether the report has Plane 2 is asked, and whether the timeline has its processes is not

## Required Fix

A question that reads native processes says, before the reader leaves the page, that this timeline holds none and what keeps
them.

## Out of Scope

Drawing processes from the report. A page with no timeline (`UX-2000`).

## Acceptance Test

On a served run with a Plane 2 report and no raw log, every process query offered says the timeline has no processes; with the
raw log none does. Dropping the check reddens it.

## Outcome (round 268, 2026-12-23)

Before is `8eaa1ca87`, after is this commit; read in the browser and in `bga analyze`.

```text
F, plane2.json alone      before  "paste the query below"   after  "no process rows: the raw Plane 2 log was not kept", 8 places
S, plane2.log.gz kept     before and after the same: none
```

`run.json` gains `trace_planes`. An exported page hands no timeline over and says nothing.

`python -m pytest -q tests/unit/test_the_page_says_it_in_the_readers_words.py` prints `14 passed`; under each mutation:

| mutation | first red |
|---|---|
| the check dropped | `test_every_process_query_says_when_the_timeline_holds_none` |
| both planes always claimed | `test_a_served_run_says_which_planes_its_timeline_holds` |
