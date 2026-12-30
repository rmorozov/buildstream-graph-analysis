# UX-4321: the CPU of a threaded linker that leaves by _exit is in no figure

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-4320`'s reading of real programs, 2026-12-29 | **Serves:** R1, R2, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`ld.lld` has threads and leaves by `_exit`. The hook writes an END there only where no other thread lives (`UX-1860`), so the linker's CPU is in neither `cpu_us` nor `binary_cost`:

```text
12 links by ld.lld --threads=4    the kernel's count 1.08 s, cpu_us 0.00 s
```

In a large C++ project that links with lld, the links are what is asked about first. `UX-4320` says how much is missed, not by which program. The spine records it, at the cost of stopping every process twice.

## Decomposition

surfaces: `_exit` in `tools/native_trace/hook.c`, `trace_reap` in `tools/native_trace/token.c`, the END's reader in `tools/bst_native_build_tracer.py`
inputs: a thread that execs, exits or is still running as another leaves; a timer's thread; a vfork child; a reaper with and without the jobserver
track: judgement: `UX-1860` refused an END beside live threads for three reproduced failures

## Required Fix

A threaded process that leaves by `_exit` has its CPU in its element's `cpu_us` and in its program's row, or its program is named among those without a figure.

## Out of Scope

A static program, which loads no hook.

## Acceptance Test

The links above (`docs/audits/data/round-353/missed_by_program.py`): `cpu_us` within 5% of the kernel's count. `UX-1860`'s walk with live threads still gives at most one END for an image. Mutation: the figure left out.
