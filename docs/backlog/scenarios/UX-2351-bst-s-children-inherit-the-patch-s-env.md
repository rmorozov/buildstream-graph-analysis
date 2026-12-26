# UX-2351: bst's children inherit BGA_BST_PATCH and BGA_BST_PATCH_LEDGER

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** breaker design pass 2 on UX-2140's Decision (round 231, 2026-12-19), a dash child of a process that ran the patch; pre-existing on main b1386cade | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3762; the guard is that row's

## Motivation

`bst_patch` pops `BGA_KEEPER_CLEAN` only. `BGA_BST_PATCH=jobserver` and `BGA_BST_PATCH_LEDGER` stay in bst's environment,
so every process bst starts (buildbox-casd, buildbox-run, the sandboxes' builds) sees them, and a nested bst would try to
patch itself onto the outer run's ledger.

## Decomposition

surfaces: `tools/jobserver/bst_patch.py`
guards: a child of a patched bst sees neither variable
gap: the patch reads its env without taking it out
track: judgement: pop after reading, unless a later stage of the same interpreter reads them again

## Required Fix

The patch pops every `BGA_BST_PATCH*` variable it reads before `cli()` runs.

## Out of Scope

The keeper's own env.

## Acceptance Test

A dash child of a patched bst prints neither variable (container).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3762`](UX-3762-for-a-while-the-pool-runs-more-jobs-than-it-has-slots.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
