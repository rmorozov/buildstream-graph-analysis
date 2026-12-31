# UX-4580: a static program that uses little CPU leaves no word of itself, and what it read is called never read

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-4344`'s own check on a real build, 2026-12-30 | **Serves:** R2, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `tracer` · wrong-figure

**Guard:** none — open, no guard named yet

## Motivation

`UX-4344` finds a static program by the CPU that no record holds. One that uses less than 0.25 s and less than 5% of its element's CPU, or 50 ms, is under its limits, for a shell's own forks leave as much. On a real build without the spine, a static program of 20 ms that read `data.bst`, beside 2 s of work that the hook saw:

```text
small.bst   never read: data.bst     (0% to 1% of its CPU is in no record)
```

A process that nobody waits for hides a longer one: its CPU is in its record and not in the kernel's count, so `missed_cpu_us` reads 0 beside a static program of 0.6 s:

```text
(./dynamic burn.c 0.8 & sleep 0.1); ./static tools/2 0.6; sleep 1     cpu_us 806750   kernel 607736   missed 0   never read: tools
```

`bga correlate` says that a dependency read only by a short static program looks the same. It cannot say of which element that is so.

Medium by the group's rule: `tracer` · wrong-figure has no other row above Low since `UX-4440` closed.

## Decomposition

surfaces: `tools/native_trace/hook.c` (its `exec` wrappers), `declared_vs_used` in `tools/bst_native_build_tracer.py`
inputs: a static program run by a shell, by `make`, by `posix_spawn`; a script whose interpreter is static; a setuid program; one that is not there
track: judgement: what looking at each program costs a build of many short processes

## Required Fix

Where a traced process starts a program that has no dynamic loader, the capture says so, and no dependency of that element is called never read without the spine.

## Out of Scope

What that program opened. Declined: only the spine sees it.

## Acceptance Test

`small.bst` above lists no such dependency; the same program linked dynamically still does. Mutation: the record of the program not read.
