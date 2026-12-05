# UX-1786: a CLONE_VM child killed inside the hook stops its creator's recording

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker on `5abfc2df` (`UX-1747`), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk1747/REPORT.md`), pre-existing P1; again on `90910b1f` as `brk380c/killvfork.c`, 2 of 100 runs on main and after `UX-1788` | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

A `CLONE_VM` child made without `CLONE_SETTLS` shares its creating thread's TLS, `g_in_hook` included. A kill while the child is inside the hook leaves the flag set, and the creator's later opens go unrecorded: `killtls` 3 of 20 runs on `5abfc2df^`, 13-20 of 20 on `5abfc2df`.

## Decomposition

surfaces: `tools/native_trace/hook.c` (`forked_unowned` and what it calls)
guards: none
gap: a reentrancy flag in TLS that a sharing child sets and can die holding
track: judgement

## Required Fix

A child killed inside the hook never stops the thread it shares TLS with from recording.

## Out of Scope

A fork from a signal handler inside the hook (`UX-1741`).

## Acceptance Test

`killtls` records the creator's later open in 100 of 100 runs. Mutation: the fix reverted (red).
