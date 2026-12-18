# UX-1973: a `build-root` override collapses every recc file onto one phantom element

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the breaker's code pass 2 on round 208 (recc lane), 2026-12-06; scratch b2* under the lane session's scratchpad; Codex on #400 (comment 4821880604, with UX-1971), 2026-12-07 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`_row_owner` prefers `dir_tag` over `resolved`. Under a project-wide `build-root: /buildstream-build`, `element_from_build_root` gives `buildstream-build` for every sandbox, so two elements sharing a shim pid publish a phantom block `buildstream-build` (hits 6, "tree and metrics disagree") while `e1.bst` and `e2.bst` read metrics null, `not-collected`.

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py` (and its tracer glue). Input classes: the reproduction above; the
UX-1808 fixtures, which must not move.

## Required Fix

Own a file by the row's nonce and its element as resolved by the run; `dir_tag` only when nothing else names the element, and never when it does not name an element of the run.

## Out of Scope

Anything outside the recc fold and its sidecar.

## Acceptance Test

The collide fixture under a `build-root` override reads e1 and e2 with their own counters and no phantom block; a mutation preferring `dir_tag` reddens it.
