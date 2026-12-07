# UX-1803: the what-if can drop an edge but cannot split an element into interface and implementation

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1800`, `UX-1802` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`bga whatif --drop-edge` (`UX-1357`) answers whether an edge is worth removing. The split question is a rewrite: the consumers that read only e's interface move to a new element `e-abi`, with its own (short) duration and its own change rate, and the rebuild cost and the critical path are re-derived. Without it, a split costs a plugin, a recipe and a capture before anyone knows whether it beats decoupling an include.

## Decomposition

Surfaces: `bga/edge_whatif.py` and the `whatif` subcommand; `UX-1802`'s interface-only edges; `UX-1800`'s rates. Input classes: a consumer that reads interface only; one that also links; a consumer reaching e only through a stack; an interface element given a runtime edge back to e; e with no measured duration.

## Required Fix

A `whatif` mode that splits a named element: interface-only consumers re-pointed at a synthetic `e-abi` of a given duration and a given rate (default: e's rate, stated as an assumption), reporting the change in expected rebuild cost and in the critical path, and refusing with a sentence when the split would leave a runtime edge from `e-abi` to e.

## Out of Scope

Writing the recipes. The interface element's own build-tool closure, which `UX-1806` lints.

## Acceptance Test

On a fixture graph with one waist and three consumers, two interface-only, the what-if moves exactly the two and reports a lower rebuild cost at a lower rate; with a runtime edge declared back to e it refuses. A mutation that moves every consumer reddens it.
