# UX-2221: the PoolController can withdraw a token the patched scheduler holds

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2213 | **Found by:** breaker on the MVP merged head a75507c63, 2026-12-15 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A scheduler release hands its token to the same iteration's harvest, so it never reaches the vault while an element
is ready: 40 consecutive `withdraw_held busy_over` ticks with the pool at 2 (`run.sh w0 --jobserver-capacity 1`).
`UX-2211`'s Proof ("only the PoolController moves the pool afterwards, under its gates") holds for clients only.

## Decomposition

surfaces: `tools/jobserver/bst_scheduler.py` settle, the PoolController's withdraw
guards: a withdraw requested while bst holds lowers the scheduler's held count within one release
gap: settle keeps tokens for the next harvest without asking the controller
track: judgement: settle writes back when a withdraw is pending, or the controller reads the scheduler's holds

## Required Fix

A pending withdraw takes the scheduler's next released token before harvest does: the withdraw ticket of
`UX-2140`'s Decision (one Decision for both rows, round 231), the second of its two commits.

## Out of Scope

Preempting a running build.

## Acceptance Test

Under `--jobserver-capacity 1` with 16 ready CPU builds, the scheduler's held count follows the pool down within
one release (container).
