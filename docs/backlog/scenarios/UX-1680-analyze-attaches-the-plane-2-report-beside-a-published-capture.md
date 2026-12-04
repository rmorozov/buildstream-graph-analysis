# UX-1680: analyze attaches the Plane 2 report beside a published capture instead of only naming it

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 192's architect, shaping UX-1572/UX-1574 (2026-12-04) | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

On `captures/fdsdk/5ec57a69-incremental-b4j4-47211049173`, `bga analyze run` prints "Plane 2 not attached to this run: a report exists at …/native-report.json" (UX-1365) and every Plane 2 Key Finding (UX-1572's projection, UX-1574's read edges, the builders contention line) is absent until the reader re-runs with `--plane2`. The in-job `analyze.txt` of every published capture has the same hole.

## Decomposition

Surfaces: `bga/cli.py` (~2195, `args.native_report = sibling_plane2(...)`), `bga/run_store.nearby_native_report`, `bga/plane2.absence`. Input classes: store run with `plane2.json`; published capture with `native-report.json` beside `run/`; a report one level up that belongs to another run.

## Required Fix

`analyze` attaches `nearby_native_report` when no `--plane2` is given and the report's run identity matches the run; a mismatch keeps UX-1365's pointer and says why.

## Out of Scope

`bga view`'s store layout.

## Acceptance Test

`bga analyze L/run` on the capture above prints the Plane 2 sections without `--plane2`; a report from another run one level up is not attached; a mutation dropping the identity check reddens it.
