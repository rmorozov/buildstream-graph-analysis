# UX-3002: a file size limit ends a traced step

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-2680`'s design pass, round 271, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A recipe under `ulimit -f` runs with that limit on the hook's log too. Once the log is past it, the hook's own write raises
SIGXFSZ in the program it watches: a 2,000,000-byte log, `ulimit -f 1024`, `cat dep1` exits 153 before it prints a byte, and 0
without the hook. Sizing the shared path table past the limit does the same.

## Decomposition

surfaces: `write_trace_line`, `write_window`, `allocate` in `tools/native_trace/hook.c`
inputs: a log past the limit, at it, under it; a table past it; the program's own SIGXFSZ pending or handled; a seccomp filter
gap: an instrument ends the build it watches

## Required Fix

No write of the hook's delivers a signal to the program: the record is refused and said as `UX-2680` says one.

## Out of Scope

The program's own writes past its limit.

## Acceptance Test

The command above exits 0 and prints its file, and a program that writes past its own limit still gets its signal. A mutation
that writes unguarded reddens it.
