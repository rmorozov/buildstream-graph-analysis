# UX-1789: without kcmp or the page, a take cannot tell whose memory it shares

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on `90910b1f` (`UX-1747`), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk380c/REPORT.md`), item 4 and `UX-1788`'s residue; on `f6b0dc76` caught up (`brk380d/REPORT.md`) items 5 and 6 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-1920; the guard is that row's

## Motivation

After `UX-1788`, these stay wrong where an install has no answer for whose memory it is in:

```text
pid-only        a worker's vfork child beside a zombie leader: kcmp says another memory   leaderexit 30/30 three identities
no kcmp, page   a fresh fork child's vfork child V installs its window as itself, and F's  vthr: V 5 F 0 (want F 5);
                own opens land in it                                                     vforks-first: V 3 F 0
kcmp, page      a CLONE_PARENT vfork child of a fresh fork child installs under its pid  by reading; not run
page, pid-only  a vfork child of a vfork child installs under the first one, a level short  nestv: V1:102 F:1 20/20 (714009cf)
any build       a CLONE_NEWPID sharing child installs as pid 1, its parent unseen         nsrel: by reading on design A
```

## Decomposition

surfaces: `tools/native_trace/hook.c` (`fresh_identity`, `install_window`)
guards: none
gap: a take with no kernel answer for "do I share my parent's memory"
track: judgement

## Required Fix

Each case counts every open under the process whose memory it ran in, or says it cannot.

## Out of Scope

Totals, which hold in every case.

## Acceptance Test

`leaderexit` under pid-only keeps one identity; `vthr` under page-no-kcmp counts F's five under F. Mutation: the fix
reverted (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-1920`](UX-1920-with-no-proc-a-vfork-child-beside-a-leader-gone-by-pthread-exit-rewrites-its-owners-window.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): vthr under page-no-kcmp 20/20: F's five opens sit under a non-F pid; nestv page: V1 103, F 0. pid-only leaderexit is now right (1 identity, 30/30).

```text
pagenokcmp vthr:  20  pid?0:1 pid?1:5        (want child=F 5)
page nestv:       20  parent:1 v1:103
pidonly nestv:    20  child:102 parent:1 v1:1
```
