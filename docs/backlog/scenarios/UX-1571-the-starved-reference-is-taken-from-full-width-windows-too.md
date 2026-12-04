# UX-1571: the starved reference is taken from an element's full-width windows, not only from windows the host left a core idle in

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R1, R2, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`uncontended_cores` is the 75th percentile of cores busy over windows with >= 1 host core idle (`_starved_fields`, `SERIAL_IDLE_CORES`). On a 4-logical host a full-width element leaves no core idle, so its full-width windows are excluded by construction and the reference is its configure/install/strip width. On `captures/fdsdk/615ab47f-cold-b4j4-46757126385` (D: 126 elements, Xeon 8573C 4/2 cores): doxygen mean 3.49 cores / reference 1.00; gcc-base 3.29 / 1.47; gcc-stage1 3.12 / 1.01; cmake-stage1 2.59 / 1.00, starved 34 s, while it overlapped openssl 17.8, icu 11.6, sqlite 5.1 min and lost ~7.7 min by hand (84 CPU-min at its builders-1 width 3.47, round 3). On `captures/fdsdk/5ec57a69-incremental-b4j4-47211049173` (L: target spirv-llvm-translator, cut llvm, EPYC 9V74 4/2 cores): llvm, alone for 2.3 h, mean 3.81 / reference 1.09.

Write-up: project folder `outsider-walk-2026-12-04/outsider-walk-round4.md`.

## Decomposition

Surface: `tools/bst_native_build_tracer.py` `_starved_fields`. Input classes: element alone at full width; full width beside a sibling; narrow phases only; no sibling-free window.

## Required Fix

The reference is taken from windows where no other element is certainly active (UX-1397's `_ActiveIntervals`), whatever the host idle; with under 30 s of those it is `starved_unknown`. Host idle keeps deciding which windows are starved.

## Out of Scope

Per-phase references; the 1.25-core serial line.

## Acceptance Test

On D, cmake-stage1 reads >= 5 min lost to siblings; on L, llvm's reference reads >= 3.5 cores and 0 starved. A synthetic element at 4.0 cores alone then 2.0 beside a sibling reads starved; a mutation back to host-idle selection reddens it.
