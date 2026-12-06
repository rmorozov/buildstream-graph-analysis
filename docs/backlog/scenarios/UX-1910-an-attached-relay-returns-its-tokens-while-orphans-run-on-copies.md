# UX-1910: an attached relay returns its tokens while orphaned jobs still run on their copies

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1854 | **Found by:** round 206's breaker, 2026-12-06 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

Design §3.4 has the relay send every token home on ctl EOF or a caught signal. When make is SIGKILLed its jobs run on
as orphans on the copies they read, so the vault is whole while copies are still out: J1 says copies out never exceed
the relay's open rows, and here open rows are 0 with 3 copies out. Measured on the breaker's scripts
(`scratchpad/b206`): `sigint_refill.py m441 1 SIGKILL` reads running + free = 6 against a pool of 4 (3 of 3);
`chain.py` with any make of 4.4.1 > 4.3 > 4.4.1 SIGKILLed, 7; the relay sent TERM or INT, 6-7. An ungated make
SIGKILLed reads 4 (its tokens leak to the audit instead).

## Decomposition

surfaces: the attach stop path in `tools/jobserver/client/token.c`; design §3.4
guards: make 4.3 and 4.4.1 SIGKILLed mid-build, each make of the nested chain, the relay sent TERM/INT/HUP
track: judgement — a token goes home only for a copy read back, or once the pool has no writer left

## Required Fix

After make dies, a token the relay holds goes home only when its copy is back or no process can hold one.

## Out of Scope

A make killed with the gate inert; `UX-1911`'s late give-back.

## Acceptance Test

The breaker's SIGKILL cells: running + free <= 4 at every sample, vault whole once the orphans exit. Mutation: send
every token home at ctl EOF (red).
