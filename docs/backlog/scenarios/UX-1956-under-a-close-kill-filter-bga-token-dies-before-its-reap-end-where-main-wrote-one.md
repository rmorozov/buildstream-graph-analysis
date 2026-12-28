# UX-1956: under a close KILL filter bga-token dies before its reap END, where main wrote one

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on #401 (`89c1c55a`, brk401), 2026-12-07 | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3767; the guard is that row's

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

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3767`](UX-3767-a-command-run-through-our-client-starts-ends-or-is-recorded-otherwise-than-without-it.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): seccomp KILL on close, same command: dies with no reap END.

```text
kill nr=3 traced=1 rc=159 lines=0
kill nr=3 traced=0 rc=0
```
