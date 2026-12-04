# UX-1620: a forked child that exits through `exit()` writes END under its parent's pid

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-189 verifier of `UX-1565`, `fork.log` under the hook (2026-12-04) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; `tools/native_trace/hook.c` is another lane's

## Motivation

`hook.c` caches `g_pid = getpid()` in its constructor (`:955`) and writes it in the destructor's END (`:931`). A
child that `fork()`s without exec and leaves by `exit()` (bash's `$(...)` and `( ... )` subshells, a pipeline's
builtin stage) runs that destructor with the parent's cached pid: an END for a process still running. One bash
recipe, `bash -c 'echo x | cat >/dev/null; (echo y; true) >/dev/null; sleep 0.3; /bin/true'`, under the hook:

```text
START pid=31864 ppid=31846 ts=2524.803986062
END pid=31864 ppid=31864 ts=2524.804725977      <- the `echo x` stage: its ppid is the bash, its pid the cached one
START pid=31866 ppid=31864 ts=2524.805552088    cat
END pid=31864 ppid=31864 ts=2524.806187191      <- the `( ... )` subshell
START pid=31868 ppid=31864 ts=2524.807859750    sleep, 0.3 s after the bash "ended"
START pid=31864 ppid=31846 ts=2525.110377823    the exec into /bin/true
END pid=31864 ppid=31846 ts=2525.110448517
```

Every reader takes the first END as the bash's: its life is 0.7 ms, not 306 ms, and a process ENDed that later
forks reads as a parent past its END. `UX-1565`'s reader re-attaches the late child to the released process's ghost,
so no false root; the bash's slot and CPU are still the subshell's.

## Decomposition

surfaces: `tools/native_trace/hook.c` (the destructor's END, `g_pid`)
guards: none yet; the Acceptance Test names one
gap: an END whose pid is not the writer's `getpid()`

## Required Fix

The destructor writes END only for the process the constructor saw (`getpid() == g_pid`), or writes its own pid;
which one is the decision this row leaves open (a forked child has no START of its own).

## Out of Scope

The escape reader (`UX-1565`); the spine's ENDs (`spine.c` reads the kernel's pid).

## Acceptance Test

The recipe above under the hook: one END for pid 31864's bash, at its exit, after `sleep`'s START. Mutation: the
cached pid written again (red).
