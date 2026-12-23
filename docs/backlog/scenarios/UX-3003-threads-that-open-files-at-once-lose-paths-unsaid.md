# UX-3003: threads that open files at once lose paths unsaid

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-2680`'s design pass, round 271, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`record_open` in `tools/native_trace/hook.c` takes a slot and an arena offset with plain reads, so two threads write over one
another. Threads that each open distinct files, 20 runs, every one with a loss and every record `dropped=0`:

```text
4 threads x 1,000 files    9,090 of 80,000 paths gone
8 threads x    40 files    1,036 of  6,400 paths gone (one window, no flush)
```

A dependency only a multi-threaded linker or indexer reads can then be called unused. `flush_open_window` also empties what
another thread added since the block was copied.

## Decomposition

surfaces: `record_open`, `flush_open_window` in `tools/native_trace/hook.c`
inputs: threads in one window, across a flush, at exit; a vfork child sharing the window; a holder killed or stopped anywhere
gap: a path is lost and nothing says so

## Required Fix

Every path two threads open at once is logged, or counted in `dropped`. Nothing waits on another thread (`UX-1788`).

## Out of Scope

A signal handler's opens during the hook's own work.

## Acceptance Test

The two runs above lose no path that `dropped` does not count, 20 of 20. A mutation back to the plain offset reddens it.
