# UX-1911: a relay stopped across its make's death gives its tokens back after the outer pool's refill

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1854 | **Found by:** round 206's breaker, 2026-12-06 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

4.4.1 top forcing -j8 (minted pool P1) > wrapper + 4.3 mid forcing -j8 (relay R2, P1 its vault) > 4.4.1 inner.
SIGSTOP R2, SIGKILL mid, SIGCONT R2 two seconds later: R2's give-back lands in P1 after the top relay R1 drained and
refilled it, and top prints `INTERNAL: Exiting with 10 jobserver tokens available; should be 8!` (3 of 3; 9 on one).
Without the stop, 0 of 6 (`race.py`, the breaker's scratchpad `b206`). The never-answering relay of `UX-1798` is the
same pause seen from make's side; this row is the books after it ends.

## Decomposition

surfaces: the attach give-back in `tools/jobserver/client/token.c`, jsgate's stop in `jsgate.c`
guards: the three-level chain, R2 stopped then continued before and after R1's refill
track: judgement — R1's stop waits for, or excludes, a relay below it that still holds P1's tokens

## Required Fix

A relay whose vault is a minted pool cannot give back into it after that pool's refill.

## Out of Scope

A relay that never resumes (`UX-1798`).

## Acceptance Test

`race.py 2`: no INTERNAL line, top's exit count equal to its seed. Mutation: R1 refills before the relays below
it are gone (red).
