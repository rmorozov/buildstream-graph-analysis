# UX-1982: an odd-named recc child is kept only when its recc was folded first

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** brk400 on #400's caught-up head 8766f8d6, 2026-12-07 (/mnt/project-files/steward-breaker-2026-12-04/brk400/REPORT.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

brk400 suspect 1, at the API: a toolchain_params shell-shim child of recc, folded in start order, reads passthrough 1 and 22000 us. In exit order, or as two shards (child first or recc first), it reads passthrough 0, with the CPU in outside. `invariant_holds` stays True, so the CPU is misfiled, not lost. End-to-end `load_and_summarize` folds in start order and was correct. A log whose inv=none merge splits a recc from that child is not yet built.

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py`. Input classes: the four fold orders brk400 tried; the shard test's splits.

## Required Fix

Decide an odd-named child's run membership in `finish`, from ancestry, as a cc-named child already is.

## Out of Scope

Anything outside the recc fold and its sidecar.

## Acceptance Test

The four orders give passthrough 1 and 22000 us, and a mutation that decides membership at add time reddens it.
