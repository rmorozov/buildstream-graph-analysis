# UX-1745: without kcmp, every fork child scans every parent thread

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-1743 | **Found by:** the steward's breaker re-pass on PR 380 (`3f7d8dcaf`), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk380b/`), item 3 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — read again on `e9256cf33` and gone; no code changed here

> 2026-12-05: `UX-1747` (`5abfc2df`) replaced the no-kcmp thread-state scan with a statm reservation test, so this premise
> likely no longer holds (`brk380b` prog4 `forkthenvforkexec 300` under nokcmp reads 901 of 901). Close it with a guard, or withdraw it.

## Motivation

The no-kcmp fallback reads `/proc/<ppid>/task/*/stat` for every parent thread at a child's first record. 2000
forks of a 1000-thread parent take 22.9 s against 15.5 s with `kcmp`, about 3.7 ms per child.

## Decomposition

surfaces: `tools/native_trace/hook.c` (`shares_parents_memory`)
guards: none
gap: the fallback's cost grows with the parent's thread count
track: judgement; may vanish with `UX-1743`'s repair

## Required Fix

A child's first record costs no more than a bounded number of `/proc` reads, whatever the parent's thread count.

## Out of Scope

Hosts where `kcmp` answers.

## Acceptance Test

The 1000-thread recipe without `kcmp` reads within 10% of the `kcmp` wall. Mutation: the full scan restored (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

No longer happens on main. No code changed in this round, so no mutation.

Read again on `e9256cf33` (gone): 1000-thread parent, 300 forks, strace -c; shares_parents_memory removed (e6434c047); no getdents64 on main.

```text
main pidonlynokcmp: openat 1541, total 1541
3f7d8dcaf:          openat 301211, getdents64 2100
```

Control: the second line is the hook at 3f7d8dcaf.
