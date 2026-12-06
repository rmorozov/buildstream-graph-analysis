# UX-1864: a reused reaper pid merges two processes into one record

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker on #393 (`fb13c96b`, F2), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk-c13/REPORT.md`) | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

In a pid namespace: reaper R1 (pid 200) runs C1 (201), R1 is SIGKILLed, C1 `_exit`s under init (no END). R2 takes pid
200 and runs C2 on 201, which `_exit`s: R2's reap END matches C1's START by (pid, ppid) and closes both STARTs as one
0.93 s record spanning two processes (20/20; main left two open records). `UX-133`'s same-parent reuse limit, now
reachable without the child writing its own END.

## Decomposition

surfaces: the reap pairing in `stream_records` and `count_unmatched_ends`, `trace_reap` in `token.c`
guards: a reused reaper pid in a pid namespace; a reaper that is not reused
track: judgement — what identity a reap END can carry beyond (pid, ppid): the reaper's start time, or the child's

## Required Fix

A reap END closes only the START of the process its reaper forked.

## Out of Scope

Hook ENDs across a reused pid (`UX-133`).

## Acceptance Test

The breaker's `r7_reaper_pid_reuse.sh` shape as a trace: two open records. Mutation: the new identity check removed.
