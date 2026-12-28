# UX-1685: the viewer has no marker for compare's host_speed and different_work verdicts

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1579` | **Found by:** round 192 breaker / verifiers, 2026-12-04 | **Serves:** — | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3776; the guard is that row's

## Motivation

`UX-1579` added the `host_speed` and `different_work` verdict kinds to `bga compare`. Both show only in compare's text and JSON. The page has no map entry or marker for either, so a viewer reader sees no glyph for them. `UX-1579`'s Outcome records that `host_speed` falls back to the diamond polygon, which is not distinct.

## Decomposition

Surfaces: `VERDICT_MARKERS` and `MARKER_SHAPES` in the compare schema; the marker drawing in `bga/viewer/views.js`; `tests/unit/test_the_compare_schema_names_every_verdict.py`. Input classes: each existing verdict kind; `host_speed`; `different_work`.

## Required Fix

Every verdict kind has a map entry and a marker. `host_speed` and `different_work` each draw a marker that no other verdict uses.

## Out of Scope

Compare's text and JSON wording.

## Acceptance Test

A page render of a compare with one `host_speed` and one `different_work` verdict shows a marker for each, distinct from the others. A mutation that removes either marker reddens the guard the implementer names here.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3776`](UX-3776-a-command-does-not-say-what-the-run-beside-it-holds-or-answers-a-mistake-with-silence.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): ran views.js markerPoint under node; VERDICT_MARKERS now maps both kinds (square, square-open) but neither is drawn.

```text
square      polygon "0.00,-1.40 1.40,0.00 0.00,1.40 -1.40,0.00"
square-open polygon "0.00,-1.40 1.40,0.00 0.00,1.40 -1.40,0.00"
diamond     polygon "0.00,-1.40 1.40,0.00 0.00,1.40 -1.40,0.00"   (no CSS rule for the two verdict classes)
```
