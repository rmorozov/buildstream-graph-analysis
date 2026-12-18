# UX-1989: the recc arms reader prices counters the fold already flagged as incomplete

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1812` | **Found by:** Codex on #400 at 377c0a87 (comment 4822828830), 2026-12-07 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_recc_arms_are_one_reading.py::test_a_warm_arm_whose_counters_the_tree_disagrees_with_is_refused`

## Motivation

A warm report with 30 deps-only invocations, 21 counted hits and no misses passed `check()`: it read a 100% hit rate and priced 21 compiles avoided. The fold had flagged it with "tree and metrics disagree" in `metrics_reason`, and the reader ignored that. UX-1988's case produces exactly this: a bind that fills after the probe.

## Decomposition

Surfaces: `tools/recc_arms.py` (`check`, `_counter_problems`). Input classes: a block with counters and a reason (from the fold's own `_block`); the five clean arms, which must not move.

## Required Fix

A recc block whose counters carry a `metrics_reason` is refused (`<arm>: tree and metrics disagree on <elements>, so the counters are not the whole run`), before any hit rate or price is read from it.

## Out of Scope

Reading a partial file as `partial` in the fold (UX-1988).

## Acceptance Test

The block built by `recc_cost._block` for 30 `m_only` against 21 hits refuses the warm arm with that one problem. Dropping the check reddens it.

## Outcome

Restores: an arm's hit rate and avoided CPU are read from whole counters, or the reading is refused.

| Mutation | Guard |
|---|---|
| the disagreement check off (`if False:`) | red: no problem, 100% read |

The check moved into `_counter_problems` to keep `check()` under ruff's C901. Risk: a Run A arm the fold flags is now refused rather than priced, and the refusal names the elements.
