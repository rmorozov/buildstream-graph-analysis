# UX-1925: a pid 1 CLONE_VM child that hides /proc writes its owner's paths a second time

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on `#380` at `ed19bbc7` (brk380h, `/mnt/project-files/steward-breaker-2026-12-04/brk380g/REPORT.md`), 2026-12-06, a regression against main | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-1920; the guard is that row's

## Motivation

A `CLONE_VM|CLONE_NEWPID` child, pid 1 of its namespace, that hides `/proc` reads its namespace as unknown with
its pid equal to the owner's, so it writes the owner's window as a snapshot; the owner flushes the same paths later.
Nothing is lost (main loses c2 on exec); r1 and c1 are written twice.

```text
HIDE=1 nsone2c.sh HOOK 10 _exit|exec   r1 x2, c1 x2, c2 x1, 10/10 in 4 cells; main r1 x1, c1 x1, c2 lost on exec
```

## Decomposition

surfaces: `leave_window`, `pidns_of` in `tools/native_trace/hook.c`
guards: the brk380h cell named below
gap: a pid namespace unread on one side, at the owner's leave
track: judgement

## Required Fix

Each path once, with c2 kept.

## Out of Scope

Losing a path to save a duplicate: the snapshot stays the fallback.

## Acceptance Test

`nsone2c.sh` x1 each, 4 cells. Mutation: the fix removed (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-1920`](UX-1920-with-no-proc-a-vfork-child-beside-a-leader-gone-by-pthread-exit-rewrites-its-owners-window.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): `HIDE=1 nsone2c.sh HOOK 10 _exit|exec`, page and pid-only: r1 and c1 twice, 10/10 in 4 cells.

```text
main:     10 written=r1:2,c1:2,c2:1
efdcc922:  5 written=r1:1,c1:1,c2:0   (exec; _exit: c2:1)
```
