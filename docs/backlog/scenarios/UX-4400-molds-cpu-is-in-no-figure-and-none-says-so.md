# UX-4400: mold links in a forked child, and neither its CPU nor its absence is said

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-4321` | **Found by:** `UX-4321`'s reading of the other threaded linkers, 2026-12-30 | **Serves:** R1, R2, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`mold` forks, links in the child and leaves by `_exit` as soon as the output is written; the child then frees its memory with nobody waiting for it. A fork
child writes no record, and the kernel adds only a child that was waited for to its parent. So `missed_cpu_us` (`UX-4320`) says that nearly nothing is missed.

```text
12 links by mold 2.30.0, 4 cores, the first process a shell      cpu_us   kernel_cpu_us   missed_cpu_us
mold -shared -o l.so huge.o                                      0.050    0.053           0.004
mold --no-fork -shared -o l.so huge.o                            0.003    1.172           1.169
```

## Decomposition

surfaces: `fork` and `_exit` in `tools/native_trace/hook.c`; the reader's first processes in `tools/bst_native_build_tracer.py`
inputs: a fork child that outlives its parent; a shell's own fork, which its parent waits for; a daemon; a fork child that execs
track: judgement: whether a fork child may say its CPU without counting twice what its parent's `children_cpu_us` holds

## Required Fix

The CPU of a fork child that nobody waits for is in its element's `cpu_us` and its program's row, or the report says that it is missed.

## Out of Scope

A shell's fork that its parent waits for: `missed_cpu_us` holds it.

## Acceptance Test

The links above without `--no-fork`: `cpu_us` within 10% of what `--no-fork` costs by the kernel's count. Mutation: the child's figure left out.
