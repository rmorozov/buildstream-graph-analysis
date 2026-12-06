# UX-1798: a relay that never answers holds make at close

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1854 | **Found by:** round 206 (`UX-1854`'s verifier, `UX-1857`'s walk, 2026-12-06) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

jsgate's stop handshake waits for the relay's done fd to reach EOF before make's `close(w)` returns (J1: the pool
must be whole before make reads its own books). A relay that is alive but never answers, whether SIGSTOPped or
wedged, holds make there for as long as it stays that way. Measured by the verifier: a stand-in relay that reads
ctl and never closes done timed out at 20 s. J4 says no make waits past one tick plus its own stall. The `UX-1857`
walk covers a relay that is SIGKILLed, not one that stays stopped.

## Decomposition

surfaces: the stop path in `tools/jobserver/client/jsgate.c`
guards: make 4.3 and 4.4.1, the relay stopped before the stop byte and after it, and a relay that never reads ctl
track: judgement — bound the wait, and say what a bound costs J1 (copies still out when make counts)

## Required Fix

A make whose relay does not answer finishes within a bounded wait and says so on stderr, and its pool is whole.

## Out of Scope

A relay that dies (`UX-1857` covers it); the relay's own vault books; its late give-back once resumed (`UX-1911`).

## Acceptance Test

A stand-in relay SIGSTOPped across the stop: make exits within the bound, with no `INTERNAL` line, and prints one
line naming the relay. Mutation: an unbounded wait (red by timeout).
