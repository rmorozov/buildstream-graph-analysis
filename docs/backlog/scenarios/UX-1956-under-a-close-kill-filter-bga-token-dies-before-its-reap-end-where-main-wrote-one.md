# UX-1956: under a close KILL filter bga-token dies before its reap END, where main wrote one

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker on #401 (`89c1c55a`, brk401), 2026-12-07 | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

Pre-existing in kind: a static traced `bga-token run` under an inherited close=KILL filter is rc 159 on main and on
head. Main wrote its reap END first (1 line); head dies in `proc_start`'s close before writing it (0 lines). Untraced,
both rc 0. The hook itself cannot load under such a filter (ld.so rc 127 or 159), so only a static token meets it.

## Decomposition

surfaces: `child_start`/`proc_start` and `trace_end` order in `tools/jobserver/client/token.c`
guards: a close KILL filter, traced
track: judgement - write the END before reading the start, or accept the residue

## Required Fix

The reap END is written whenever main's would have been, or the residue is recorded as accepted.

## Out of Scope

The SIGSYS itself, which main shares; make's "should be 4" after SIGKILL of a distributor (a killed holder cannot
give back).

## Acceptance Test

Under a close KILL filter, traced, the log holds the child's reap END. Mutation: start read before the write (red).
