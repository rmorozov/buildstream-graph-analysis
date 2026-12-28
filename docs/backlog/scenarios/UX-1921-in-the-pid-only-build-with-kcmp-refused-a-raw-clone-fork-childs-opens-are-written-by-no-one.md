# UX-1921: in the pid-only build with kcmp refused, a raw clone fork child's opens are written by no one

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on `#380` at `60aedcad` (`/mnt/project-files/steward-breaker-2026-12-04/brk380g/REPORT.md`), 2026-12-06, a regression against main | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-1920; the guard is that row's

## Motivation

A child made by raw `clone` or `clone3` is not the `fork` wrapper's child: it folds into its parent's copy (kcmp -1),
and at its leave finds its parent alive and no proof it left, so nobody writes the copy.

```text
rf.sh HOOK 10 deny raw|clone3 open exit|_exit|exec, pid-only   c1 lost 10/10 in 6 cells; main: under C on exit and exec
```

## Decomposition

surfaces: `place_window`, `owner_gone` in `tools/native_trace/hook.c`
guards: the brk380g cell named below
gap: raw clone, clone3, kcmp refused, pid-only
track: judgement

## Required Fix

A raw-clone fork child's opens reach the log under some key in the pid-only build with kcmp refused.

## Out of Scope

The other brk380g rows; `UX-1789`'s labels.

## Acceptance Test

`rf.sh` 6 cells, c1 written 10/10. Mutation: the new proof removed (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-1920`](UX-1920-with-no-proc-a-vfork-child-beside-a-leader-gone-by-pthread-exit-rewrites-its-owners-window.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): brk380g `rf.sh pidonly 10 deny raw|clone3 open exit|_exit|exec`: c1 lost 10/10 in all 6 cells.

```text
-- raw exit    main: 10 c1=lost r1x1 r2=1 blocks=1    efdcc922: 10 c1=C
-- clone3 exec main: 10 c1=lost r1x1 r2=1 blocks=2    efdcc922: 10 c1=C
```
