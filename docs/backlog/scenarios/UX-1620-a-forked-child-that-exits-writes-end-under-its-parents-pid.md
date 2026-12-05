# UX-1620: a forked child that exits through `exit()` writes END under its parent's pid

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the round-189 verifier of `UX-1565`, `fork.log` under the hook (2026-12-04) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

## Outcome (round 197, 2026-12-04) — 🟢 Done

**Premise:** held — a fork child that leaves by `exit()` writes END under the pid the constructor cached.

### The gap and the close, measured

`bash -c 'echo x | cat >/dev/null; (echo y; true) >/dev/null; sleep 0.3; /bin/true'` under the hook built from
`02686548f`, then this row's (`BST_TRACE_LOG` only, the first four fields of each line):

```text
02686548f                                    this row
START pid=1749 ppid=1746 ts=368.079937223    START pid=1757 ppid=1746 ts=368.398590537
END pid=1749 ppid=1749 ts=368.080848054      START pid=1759 ppid=1757 ts=368.401354868   cat
START pid=1751 ppid=1749 ts=368.082267142    END pid=1759 ppid=1757 ts=368.401486762
END pid=1751 ppid=1749 ts=368.082457274      START pid=1761 ppid=1757 ts=368.403655079   sleep
END pid=1749 ppid=1749 ts=368.082961955      END pid=1761 ppid=1757 ts=368.704064811
START pid=1753 ppid=1749 ts=368.084302118    START pid=1757 ppid=1746 ts=368.706282779   exec /bin/true
END pid=1753 ppid=1749 ts=368.384653532      END pid=1757 ppid=1746 ts=368.706343739
START pid=1749 ppid=1746 ts=368.386730427
END pid=1749 ppid=1746 ts=368.386786556
```

Three ENDs for 1749 before, the first 0.9 ms into a 307 ms life; one after, 0.3 s past `sleep`'s START. The
destructor writes END only in the process the constructor ran in: `UX-1613`'s WIPEONFORK page reads 0 in a fork
child, and the pid compares by raw `getpid` (glibc < 2.25 caches it across a raw clone); without the page
(kernel < 4.14, `-DHOOK_PID_ONLY`) the pid alone decides. The guard runs the recipe in both builds.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | `if (is_mine(MARK_PROCESS, g_pid))` → `if (1)`: the cached pid written again | both builds of the guard, 2 |

### Deviation from the Required Fix

None: the row's open choice is taken as "no END" — a fork child has no START, and its own pid would read as a
process the log never began.
