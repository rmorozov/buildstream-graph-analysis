# UX-1955: run's own END calls getppid, so a filter that kills getppid SIGSYSes the token

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker on #401 (`89c1c55a`, brk401), 2026-12-07 | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

UX-1861's `trace_self` makes a traced `run` call getppid, which main's `run` never did. brk401: `secc kill 110
bga-token run ... -- strue` with BST_TRACE_LOG set reads rc 159 on head, 0 on main; untraced 0. The filter is contrived.

## Decomposition

surfaces: `trace_self` in `tools/jobserver/client/token.c`
guards: a getppid KILL filter, traced
track: judgement - read the ppid once at start, or accept the residue

## Required Fix

A traced `run` makes no syscall on its exit path that main's `run` did not, or the residue is recorded as accepted.

## Out of Scope

The hook's own exit path under seccomp (`UX-1860`, won't-fix).

## Acceptance Test

`run` under a getppid KILL filter, traced, returns the child's status. Mutation: getppid back in `trace_self` (red).
