# UX-2440: sandbox-layer CPU is outside every element, and the page is silent

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1860 | **Found by:** UX-2371's reading (bga-bench run 50503098503) and UX-1860's re-read, 2026-12-21 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`buildbox-fuse` serves every write a sandboxed build makes, outside every element's process tree. On `13-mixed-graph`
it burned 17.8 s at 2 builders and 39.5 s at 8 on CodSpeed x64 (run 50503098503), and ~1.25 s per narrow element on
this container (`generate.sh`'s 43,402 one-line writes: 0.14 s outside the sandbox, 1.1-1.2 s of `sh` plus the
daemon's share inside it). UX-1860 now counts the `sh`; the daemon's CPU is host CPU bga charges to nobody, and the
page does not say so.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py` (per-element CPU), the capture's sampler inputs, the page's CPU section
inputs: a FUSE-backed write storm, `buildbox-fuse` and `buildbox-casd` outside every element, a capture with no sampler
journey: the capture journey's per-element CPU; extends `UX-2371`
gap: sandbox-layer CPU is real host CPU that no element's measured CPU holds

## Required Fix

Measure `buildbox-fuse` (and `buildbox-casd`) CPU per capture, and state it beside per-element CPU as sandbox-layer
CPU outside every element, with its size; attribute it to an element only where the daemon is per-sandbox and its
pid is known.

## Out of Scope

Rewriting the example's generator; why the per-write cost grew with builders on CodSpeed and not here (1 vs 4
builders: `sh` 4.62 -> 5.11 s, fuse 5.20 -> 4.95 s for 4 elements).

## Acceptance Test

A capture whose element makes a write storm through the FUSE view reports the daemon's CPU, or says it was not
measured.
