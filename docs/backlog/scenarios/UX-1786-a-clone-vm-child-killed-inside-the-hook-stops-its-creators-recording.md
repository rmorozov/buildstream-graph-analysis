# UX-1786: a CLONE_VM child killed inside the hook stops its creator's recording

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker on `5abfc2df` (`UX-1747`), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk1747/REPORT.md`), pre-existing P1; again on `90910b1f` as `brk380c/killvfork.c`, 2 of 100 runs on main and after `UX-1788` | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_open_is_recorded_whoever_is_in_the_hook.py`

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

## Outcome (round 280, 2026-12-23) — 🟢 Done

**Premise:** held; `UX-3010`'s first point, no flag, closes it with `UX-3011`.

### The gap and the close, measured

`killtls` with 100 children killed a run, 100 runs, the creator's later open in a block of the log: main 63, here 100. With its
own 5 children: main 99 and 98, here 100 and 100, without and with the sandbox's table.

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| the flag back | `test_a_sharer_killed_in_the_hook_does_not_stop_its_creator` |

**Deviation:** none.
