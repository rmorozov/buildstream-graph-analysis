# UX-1789: without kcmp or the page, a take cannot tell whose memory it shares

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker on `90910b1f` (`UX-1747`), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk380c/REPORT.md`), item 4 and `UX-1788`'s residue | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

After `UX-1788`, these stay wrong where the take has no answer (ffvv and the last lose opens):

```text
pid-only        a worker's vfork child beside a zombie leader: kcmp says another memory   leaderexit 30/30 three identities
no kcmp, page   a fresh fork child's vfork child V takes as itself, F's thread's opens with it  vthr: F 1 V 4 (want F 5)
no kcmp, page   vfork children taking in turn lose one's opens to a hand-off racing an open  ffvv: 1 of 100 runs
kcmp, page      a CLONE_PARENT vfork child of a fresh fork child takes under its own pid  by reading; not run
pid-only, no kcmp  a sharing taker paused 100 ms reads as a fork copy: released, opens lost  by reading; not run
```

## Decomposition

surfaces: `tools/native_trace/hook.c` (`taker_identity`, `claim_window`)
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
