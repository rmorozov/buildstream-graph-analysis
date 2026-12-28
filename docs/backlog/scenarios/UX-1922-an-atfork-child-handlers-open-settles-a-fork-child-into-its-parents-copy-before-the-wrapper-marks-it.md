# UX-1922: an atfork child handler's open settles a fork child into its parent's copy before the wrapper marks it

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on `#380` at `60aedcad` (`/mnt/project-files/steward-breaker-2026-12-04/brk380g/REPORT.md`), 2026-12-06, a regression against main | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-1920; the guard is that row's

## Motivation

The `fork` wrapper marks its child only once the real `fork` returns, after the program's own atfork child handlers;
in the pid-only build with kcmp refused a handler's open settles the child into the parent's copy, and every later
open of the child is counted under the parent.

```text
af.sh HOOK 10 deny open exit, pid-only   c0, c1 under P 10/10; main: under C
```

## Decomposition

surfaces: `fork`, `place_window` in `tools/native_trace/hook.c`
guards: the brk380g cell named below
gap: an atfork child handler that opens; pid-only; kcmp refused
track: judgement

## Required Fix

A fork child's opens count under the child even when a handler opens first.

## Out of Scope

The other brk380g rows; `UX-1789`'s labels.

## Acceptance Test

`af.sh` under C 10/10. Mutation: the mark moved back after the handlers (red). No atfork handler of the hook's own (UX-1550).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-1920`](UX-1920-with-no-proc-a-vfork-child-beside-a-leader-gone-by-pthread-exit-rewrites-its-owners-window.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): brk380g `af.sh pidonly 10 deny open exit`.

```text
main:     10 c0=P c1=P r1x2 r2=1 blocks=2
efdcc922: 10 c0=C c1=C
```
