# UX-1744: kcmp blocked and a foreign /proc reads a vfork child as not shared

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker re-pass on PR 380 (`3f7d8dcaf`), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk380b/`), item 2; again by the steward's breaker on `5abfc2df` (`brk1747/REPORT.md`, P2: a pid namespace without `--mount-proc` reads an unrelated host process as pid 1, 20 of 20) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — read again on `e9256cf33` and gone; no code changed here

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

## Outcome (round 325, 2026-12-26) — 🟢 Done

No longer happens on main. No code changed in this round, so no mutation.

Read again on `e9256cf33` (gone): pid-only-no-kcmp, `unshare -pf` (foreign /proc) `prog mtvfork 300`: main 1 process, every open recorded, 3/3.

```text
hook-pidonlynokcmp.so mtvfork expect 20310 relative 20310 processes 1 pids 1
hook_3f7.so mtvfork expect 71451 relative 67971 processes 301 pids 301
```

Control: hook built at 3f7d8dcaf (second line): 301 pids, 3-5% of opens lost, 3/3.
