# UX-1811: the per-invocation pipeline tax is read per capture but not fitted against the graph's closure size

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R5, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · message

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Splitting adds elements, and BuildStream pays per invocation. Measured with BuildStream 2.8.2, warm no-op `bst build` on `import` elements depending on 4 earlier ones: 1,516 elements 6.3 s, 6,061 elements 27–33 s (resolving 18–21 s, query cache 7–9 s). The cost follows the sum of runtime-closure sizes (17.5 million closure visits at 6,061), not N. A first `bst show` reading on an empty cache suggested N^1.7; with nested stacks instead of one 12,000-wide top stack the same graphs scaled near N^1.1. `pipeline_overhead` already reads loading, resolving and query-cache per capture (P4-14: 2,001 elements, 8 s).

## Decomposition

Surfaces: `_compute_pipeline_overhead` in `bga/analyzer.py`; the graph's runtime closures; the store's captures per host class. Input classes: one capture; several captures of one host class at different graph sizes; mixed host classes; a capture with a remote cache configured.

## Required Fix

Over a store's captures, fit resolving and query-cache seconds against the sum of runtime-closure sizes per host class, publish the coefficients and their spread, and price a proposed element count change with them. Fewer than three graph sizes in a class is a refusal, not a fit.

## Out of Scope

BuildStream's own performance. Cold remote pulls.

## Acceptance Test

Fitted on synthetic projects of 1,500, 3,000 and 4,500 elements on one host, the coefficient prices a held-out 6,000-element project within the spread of its measured repeats; with one capture it refuses. A mutation fitting against element count reddens a fixture where the two disagree.
