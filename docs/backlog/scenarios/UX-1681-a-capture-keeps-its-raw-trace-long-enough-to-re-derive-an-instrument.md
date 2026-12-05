# UX-1681: a published capture keeps its raw trace long enough to re-derive a tracer-side instrument

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 192's architect, shaping UX-1571/1573/1577 (2026-12-04) | **Serves:** R4 | **Topic:** capture | **Area:** tools/native_trace | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

UX-1571, UX-1573 and UX-1577 change what the tracer derives at report time, and no published capture can show the change: `real-project-capture.yml` drops the raw log (L: "full log dropped from the tarball: 520386213 bytes; first 4 MB kept"), and `native-report.json` holds no per-window samples. Reading the three rows on real data costs two re-captures, about 6 runner-hours, where re-running `bst_native_build_tracer report` on a kept log would take minutes. Optimization: the cost cut is those runner-hours per tracer-side row.

## Decomposition

Surfaces: `.github/workflows/real-project-capture.yml` (the publish step), `tools/bst_native_build_tracer.py report`. Input classes: log under the artifact limit; over it; a report re-derived from the kept log equal to the in-job one.

## Required Fix

Measure first: the compressed size of L's raw log and whether `report` rebuilds the CPU windows from it. Then keep it as a short-retention compressed artifact (not in the capture branch), and name the re-derive command in the capture's context file.

## Out of Scope

Keeping it in git.

## Acceptance Test

A capture's artifact holds the raw log; `bst_native_build_tracer report` on it reproduces the in-job `native-report.json` byte-for-byte; the measured size and re-derive time are pasted.
