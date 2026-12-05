# UX-1743: without kcmp, a fork child whose parent thread waits in vfork reads as shared

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker re-pass on PR 380 (`3f7d8dcaf`), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk380b/`), item 1 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

> 2026-12-05: `UX-1747` (`5abfc2df`) replaced the no-kcmp thread-state scan with a statm reservation test, so this premise
> likely no longer holds (`brk380b` prog4 `forkthenvforkexec 300` under nokcmp reads 901 of 901). Close it with a guard, or withdraw it.

## Motivation

Where `kcmp` fails at run time (EPERM under Docker's default seccomp), `hook.c` reads a child as shared when a
parent thread in D lists it in `task/<tid>/children`. A real fork child A whose forking thread then vforks a
second child B finds that thread in D with A in its list, so A never takes its window. `prog4 forkthenvforkexec
300` under `nokcmp` records 677-730 of 901 opens (with kcmp 901/901); `dash -c '( ... ; exec /bin/true ) &'`
779/900; Python fork plus `subprocess.run` 748/900. Better than main, which folds by max.

## Decomposition

surfaces: `tools/native_trace/hook.c` (`shares_parents_memory`, `task_waits_for_me`)
guards: none
gap: a fork child reads as a vfork child when its parent thread waits in a later vfork
track: judgement (a fork-only pthread_atfork child mark, against round 188's withdrawal; or the D thread's newest child must be this pid)

## Required Fix

Without `kcmp`, a fork child takes its window whatever its parent's threads are doing; a vfork child still never
does.

## Out of Scope

Hosts where `kcmp` answers; the thread-scan cost (`UX-1745`).

## Acceptance Test

`prog4 forkthenvforkexec 300` under the `nokcmp.c` seccomp wrapper (kept as a fixture) records 901 of 901 in
every build; `mtvfork` still reads one process. Mutation: the fix reverted to `3f7d8dcaf`'s test (red).
