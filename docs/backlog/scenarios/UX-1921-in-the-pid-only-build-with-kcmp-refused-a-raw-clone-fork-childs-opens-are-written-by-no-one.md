# UX-1921: in the pid-only build with kcmp refused, a raw clone fork child's opens are written by no one

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker on `#380` at `60aedcad` (`/mnt/project-files/steward-breaker-2026-12-04/brk380g/REPORT.md`), 2026-12-06, a regression against main | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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
