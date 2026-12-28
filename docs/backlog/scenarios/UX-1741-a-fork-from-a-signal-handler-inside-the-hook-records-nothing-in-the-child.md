# UX-1741: a fork from a signal handler inside the hook records nothing in the child

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's deep breaker on PR 380 (`c68602f59`), 2026-12-04 (`/mnt/project-files/steward-breaker-2026-12-04/brk380/REPORT.md`), item 4 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — read again on `e9256cf33` and gone; no code changed here

## Motivation

`g_in_hook` is thread-local and set while the hook records an open. When a signal handler forks during that
time, the child inherits `g_in_hook = 1`. A child that never returns into the interrupted hook call, because it
exits from the handler or longjmps out, records none of its opens. `prog sig 50 x` (a timer handler forks;
each child opens 2): 13 of 50 children recorded nothing, losing 26 of 100 opens, at `c68602f59` and on main alike.

## Decomposition

surfaces: `tools/native_trace/hook.c` (`g_in_hook`, the open wrappers)
guards: none
gap: a fork child's `g_in_hook` is its parent's, set
track: judgement (key the guard on the pid or the WIPEONFORK page, so a fork child starts it clear)

## Required Fix

A fork child that has not re-entered the hook does not inherit its parent's in-hook state. A child that resumes
the interrupted hook call still completes it without recursion.

## Out of Scope

Opens a signal handler makes in the same process while the hook is mid-record. These pass through unrecorded by
design.

## Acceptance Test

`prog sig 50 x` records 100 of 100 child opens. Mutation: the child's guard inherited again (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

No longer happens on main. No code changed in this round, so no mutation.

Read again on `e9256cf33` (gone): brk380 `prog sig 50 x`, page hook on main: all 50 fork children have a 2-open window (100 of 100), 3/3.

```text
START 1 END 1 identities with window 51 dist Counter({2: 50, 4215: 1}) r3 lines 50
```

Control: hook built at c68602f59, same recipe: 29 of 50 children's r3 lines.
