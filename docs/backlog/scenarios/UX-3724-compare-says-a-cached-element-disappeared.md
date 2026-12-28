# UX-3724: `bga compare` says an element served from the cache disappeared

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** walk seed 12, finding 6 (2026-12-25) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3777; the guard is that row's

## Motivation

A full run against an incremental one with `--allow-mismatch` prints "core.bst: disappeared (11.05s, no delta to compare)" and "8 disappeared" under
"Declared graph: unchanged (34 -> 34 edges)" (`0e8e0747d`). The eight were cached: they are in both graphs and were not built.

## Decomposition

Input classes: cached in one run; removed from the graph; a run with no graph. Journey: a cold capture against the next one.

## Required Fix

The text says "not built in the candidate" for an element that its graph still holds, and "disappeared" for one that left the graph.

## Out of Scope

Any other command's answers and exit codes.

## Acceptance Test

A pair with one element cached and one removed reads one of each (container).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3777`](UX-3777-a-comparison-tells-noise-a-cache-hit-or-an-unmeasured-part-as-a-result.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
