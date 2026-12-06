# UX-1808: recc's potential, hit rate and preprocess overhead are not read per element, so its saving is a guess

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1800` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R1, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-680` prices compiler offload (compiles moved out of the sandbox). A recc in cache-only mode is a different saving: a hit skips the compile but still runs `compiler -M`, and a miss pays both, so it nets out only above a hit rate. recc writes `recc.action_cache_hit` and `recc.action_cache_miss` to `RECC_METRICS_FILE` when `RECC_ENABLE_METRICS` is set; the file must land where the capture collects from the sandbox. Plane 2 already sees the `-M` and compiler processes. Before anyone stages recc, the potential is readable without it: compiler-proper CPU share (`UX-1573`) times the element's re-key rate (`UX-1800`).

## Decomposition

Surfaces: the capture's sandbox collection; the Plane 2 process reader (recc as the parent of a compiler); a per-element recc table. Input classes: recc absent; recc with metrics off; hits and misses mixed; `RECC_CACHE_ONLY` unset (see `UX-1813`); a C element and a C++ element.

## Required Fix

Per element: the recc potential (compiler-proper CPU × re-key rate), and when recc ran, its invocations, hits, misses from the metrics file, the CPU spent in `-M` runs under recc, and the compile CPU the hits avoided, estimated from the misses of the same element. The measured half is absent, not zero, when recc did not run.

## Out of Scope

Deploying recc. A shared action cache.

## Acceptance Test

On the cold `bst-examples` capture the potential ranks the compile-bound element first. A synthetic Plane 2 fixture with a recc parent, `-M` children, compiler children and a metrics file of 3 hits and 1 miss reads 3 hits, 1 miss and a preprocess cost above zero; with recc absent the measured half is absent. A mutation counting every compiler child as a miss reddens it. The real hit rate is `UX-1812`'s owner reading.
