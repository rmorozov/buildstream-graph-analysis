# UX-1923: in the pid-only build a daemon child records under its parent once the parent is gone

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on `#380` at `60aedcad` (`/mnt/project-files/steward-breaker-2026-12-04/brk380g/REPORT.md`), 2026-12-06, a regression against main | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-1920; the guard is that row's

## Motivation

A `daemon` child folds into its parent's copy when kcmp cannot see the parent (ESRCH, -1) and writes it under the
parent's pid at its leave. Its paths are kept; its counts go under the wrong key.

```text
rf.sh HOOK 10 deny|allow daemon open exit|_exit|exec, pid-only   deny: c1 under P 10/10 x3; allow: 5-7/10; main: under the child
```

## Decomposition

surfaces: `daemon`, `place_window` in `tools/native_trace/hook.c`
guards: the brk380g cell named below
gap: daemon, pid-only, kcmp allowed and refused
track: judgement

## Required Fix

A daemon child's opens count under the child in the pid-only build.

## Out of Scope

The other brk380g rows; `UX-1789`'s labels.

## Acceptance Test

`rf.sh daemon` cells under the child 10/10. Mutation: the fix removed (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-1920`](UX-1920-with-no-proc-a-vfork-child-beside-a-leader-gone-by-pthread-exit-rewrites-its-owners-window.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): brk380g `rf.sh pidonly 10 deny|allow daemon open exit|_exit|exec`: c1 under P.

```text
deny exit/_exit/exec: 10 c1=P r1x1
allow exit: 4 c1=P, 6 c1=other; _exit: 6 c1=P; exec: 4 c1=P
```
