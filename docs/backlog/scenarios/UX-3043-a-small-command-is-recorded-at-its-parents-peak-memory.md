# UX-3043: a small command is recorded at its parent's peak memory

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-3041`'s breaker (round 273) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The hook reports `ru_maxrss`, which survives exec: a command that a large process started reads at least that process's size at the
fork. `UX-3041` counts each such command as a large job and gives fewer jobs. A small child of a 700 MiB parent (`inh.py`,
`memory-gate-round-273/layer-2/architect/`) and a 10 GiB driver with twelve small children, 118 GiB / 32 (`w.py`):

```text
child of a 700 MiB parent     ru_maxrss 709 to 714 MiB, VmHWM 13 MiB
the driver's build            231 jobs done at the advised flags, 713 at the default, which never had under 95 GiB free
```

## Decomposition

surfaces: `tools/native_trace/hook.c` (`format_rusage`)
guards: a small child of a 700 MiB parent reports under 512 MiB
gap: `spine.c` reads `VmHWM`, the hook does not
track: bounded

## Required Fix

Where `ru_maxrss` is past 512 MiB the hook reads `VmHWM` from `/proc/self/status` and reports that, or `ru_maxrss` where it cannot.
Below it nothing is read, so a build of small commands pays nothing.

## Out of Scope

Peaks under 512 MiB; the spine.

## Acceptance Test

A small child of a 700 MiB parent is captured under 512 MiB, and a job that itself holds 700 MiB at that size (container).
