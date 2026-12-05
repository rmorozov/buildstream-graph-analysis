# UX-1744: kcmp blocked and a foreign /proc reads a vfork child as not shared

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker re-pass on PR 380 (`3f7d8dcaf`), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk380b/`), item 2 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

With `kcmp` blocked and a pid namespace whose mounted `/proc` is another namespace's, the task scan finds no
parent and `shares_parents_memory` returns -1. The pid-only no-kcmp build reads -1 as not shared, so every vfork
child takes the window: 302 pids, 7% of opens lost.

## Decomposition

surfaces: `tools/native_trace/hook.c` (`forked_unowned` on an unknown answer)
guards: none
gap: an unknown answer lets a vfork child take its parent's window
track: judgement

## Required Fix

An unknown answer never lets a process take the window it may share; it records into the window it has.

## Out of Scope

Making the answer known in that namespace.

## Acceptance Test

The breaker's foreign-`/proc` recipe in the pid-only no-kcmp build reads one process and loses no opens.
Mutation: -1 read as not shared again (red).
