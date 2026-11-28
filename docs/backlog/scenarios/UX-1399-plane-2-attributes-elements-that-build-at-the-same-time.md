# UX-1399: Plane 2 attributes elements that build at the same time

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R2, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

fdsdk sets `build-root: /buildstream-build`. On `783dba2b-cold-b4j4-45353008659`, 62.4% of processes are attributed; 42 of 42
unattributed elements over 1 min overlapped another, 6 of 6 that ran alone were attributed. At `--builders 1`
(`783dba2b-incremental-b1j4-46138924901`) attribution is 100%. openssl and icu, the elements whose contention UX-1397 measures, are
invisible exactly when they matter.

## Decomposition

Input classes: build-root override with overlapping sandboxes; with serial sandboxes; no override. Surfaces:
`tools/native_trace/bwrap_shim.py`, `tools/bst_native_build_tracer.py` (`resolve_junction_names`, the UX-56 correlation). The
shim sees each sandbox's argv; the key that survives the override is the judgement.

## Required Fix

Attribute each sandbox to its element by a per-sandbox key that a build-root override does not collapse, falling back to timing only
when the key is absent; the coverage line names how many sandboxes each mechanism resolved.

## Out of Scope

Junction naming (UX-1320's); spine coverage.

## Acceptance Test

A tracer unit fixture of two overlapping sandboxes under one build-root resolves both to their elements; a mutation removing the
per-sandbox key reddens it. Field reading: a cold fdsdk capture dispatched from the branch reads attribution ≥ 95%.

## Outcome
