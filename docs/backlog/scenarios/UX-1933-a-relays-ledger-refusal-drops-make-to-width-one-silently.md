# UX-1933: a relay whose ledger write hits ENOSPC drops the build to width 1 and says nothing

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 209's breaker code pass on 12cced0a7 (pre-existing; head and base) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

With the relay's ledger on a full filesystem (an 8 KiB filled tmpfs), a relayed make 4.4.1 under a pool of 4 ends
rc 0 with peak 1 of 4, empty stderr and every vault byte back, at both the lane head (fifo sub-pool) and the base
(pair). The books stay whole by refusing every take, which is right, but a pilot reads a serial build with no reason.

## Decomposition

surfaces: the relay's acquire path in `tools/jobserver/client/token.c`
guards: ENOSPC on the ledger under a relayed make
gap: a refused row is silent
track: judgement — one stderr line per relay on the first refused row

## Required Fix

The first refused ledger row makes the relay say, once, that it runs at width 1 and why.

## Out of Scope

Writing the ledger elsewhere.

## Acceptance Test

ENOSPC on the ledger: one stderr line naming the ledger and errno 28; books whole. Mutation: the line removed (red).
