# UX-1920: with no /proc, a vfork child beside a leader gone by pthread_exit rewrites its owner's window

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker on `#380` at `60aedcad` (`/mnt/project-files/steward-breaker-2026-12-04/brk380g/REPORT.md`), 2026-12-06, a regression against main | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

With `/proc` unreadable `proc_state` reads 0, so a zombie leader is never retried through a live thread; kcmp's 1
(a zombie has no memory) reads as another memory, and every vfork child that execs writes the owner's whole window.

```text
logsize.py HOOK allow unshare -m sh -c "mount -t tmpfs none /proc && exec zleader 2000 200"   head 17.77 MB, main 0.152 MB
```

## Decomposition

surfaces: `owner_memory` in `tools/native_trace/hook.c`
guards: the brk380g cell named below
gap: an owner with no `/proc` and a zombie leader; a real fork child with no `/proc`
track: judgement

## Required Fix

A leader gone by `pthread_exit` is told apart from another memory without `/proc`, or no answer is read as no proof.

## Out of Scope

The other brk380g rows; `UX-1789`'s labels.

## Acceptance Test

The `zleader` cell under a tmpfs `/proc` at main's size, 5/5. Mutation: the retry removed (red).
