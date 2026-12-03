# UX-1544: a dead host wrapper's `('c', n)` tokens are neither refunded nor named in the broker's final row

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-184 lane A walk (`UX-1529`, `UX-1530`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

The seed walk was red at `72a6d6d18`, before round 184, on seeds 94, 1133, 1717 and 2056 (the lane A note also lists
2873). A dead host wrapper's `('c', n)` tokens leave the books neither refunded nor named in the broker's final row, so
the final balance does not close. At head the same seeds are not red: the park points moved, so the walk no longer
reaches the window. The walk's runner is not in the tree (`UX-1539`), so the figures are the round's record, not a
rerun.

## Decomposition

surfaces: the broker's token accounting for a dead host wrapper in `tools/jobserver/`
guards: a dead wrapper's `c` tokens are refunded, and the final row names them
gap: a window in which a wrapper's `c` tokens are lost without a row
track: judgement

## Required Fix

Refund a dead host wrapper's `('c', n)` tokens and name them in the broker's final row, so the final balance closes on
every seed the Motivation lists.

## Out of Scope

The park points themselves; re-deriving the walk's seed list (`UX-1539`).

## Acceptance Test

A named seed test at the pre-move park points (fixed, not the head's) is red at `72a6d6d18`'s accounting on seeds 94,
1133, 1717 and 2056 and green after the fix. Mutation: drop the refund line, and the test reddens.

## Outcome
