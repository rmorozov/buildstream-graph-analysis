# UX-2936: Investigate hands over a process query the timeline cannot answer

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the `bga view` design review, round 266, on Perfetto's released UI, 2026-12-23 | **Serves:** R2 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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
