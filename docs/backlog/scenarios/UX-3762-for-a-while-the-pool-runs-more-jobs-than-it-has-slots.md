# UX-3762: for a while the pool runs more jobs than it has slots

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `pool` · over-pool

**Guard:** none — open, no guard named yet

## Motivation

A build let past the floor, a holder paid at its exit that holds on, a loan that outlives its reason, and a withdraw that reaches only unread tokens: in each the pool gives out more than it has and takes it back late.

The lines that wait with it: `dev_lows.py --group pool over-pool`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-2046`](UX-2046-poolcontroller-withdraws-only-unread-tokens-so-under-a-saturating-make-the-pool-holds-at-its-seed.md) PoolController withdraws only unread tokens, so under a saturating make the pool holds at its seed. *Seen again: stock pool withdraws only unread tokens.*
- [`UX-2351`](UX-2351-bst-s-children-inherit-the-patch-s-env.md) bst's children inherit BGA_BST_PATCH and BGA_BST_PATCH_LEDGER. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `tools/jobserver/controller.py`, `broker.py`, `bst_scheduler.py`, `lender.py`, `bst_patch.py`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

What the pool has lent is counted at one place, and a grant past the ceiling is refused there or ends within a stated time.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each case under a pool of 4: the jobs at once are at most 4, or above it for no longer than the stated time. `UX-2046`'s sim peaks at 2. A mutation that skips the count reddens it.
