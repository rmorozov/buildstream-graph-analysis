# UX-1813: a compile that ran in buildbox-casd's execution pool is not flagged, though it escapes the jobserver and Plane 2

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1808` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

BuildStream starts buildbox-casd with `--buildbox-run --jobs=builders×max-jobs`, a local execution instance behind `remote-apis-socket`. A recc without `RECC_CACHE_ONLY` sends its compiles there: a second parallelism pool no jobserver governs, outside the sandbox tree Plane 2 hooks. recc runs `compiler -M` before its lookup, so an escaped compile looks like a hit in the process tree: a `-M` child and no compiler-proper child. Only recc's own metrics tell them apart.

## Decomposition

Surfaces: the Plane 2 process tree; a capture finding. Input classes: recc with a `-M` and a compiler child (local miss); `-M` only and the metrics say hit; `-M` only and the metrics say miss; recc absent.

## Required Fix

A finding per element: recc invocations with a `-M` child and no compiler-proper child, minus the hits in recc's metrics (`UX-1808`), counted as compiles that ran elsewhere.

## Out of Scope

Configuring recc. Reading casd's own logs.

## Acceptance Test

A Plane 2 fixture with one `-M`-only recc invocation and metrics saying hit reads none escaped; the same with metrics saying miss reads one. A mutation that ignores the metrics reddens the first.
