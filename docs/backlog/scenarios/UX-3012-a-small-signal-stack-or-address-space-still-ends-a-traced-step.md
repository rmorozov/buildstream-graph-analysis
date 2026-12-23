# UX-3012: a small signal stack or address space still ends a traced step

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 274's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/native_trace/hook.c` · capacity

**Guard:** none — open; the Acceptance Test names the guard to write

**Invariant:** the hook never changes the exit of the program it watches.

## Motivation

Round 271 read 7,456 bytes as the smallest signal stack a leaving handler survives on (7,328 before), and 1 MiB more address space a
window (`ulimit -v 5000` worked before, 6,250 is needed). Since `UX-3008` an absolute path opens on 5,000 bytes, but a relative
one still needs its `PATH_MAX` buffer: exit 139 on 8,192 bytes, 0 from 10,000. A window whose lock is never given back, in a sandbox
with no table, writes a block for each open: 100,001 blocks for 5 paths opened 20,000 times.

## Decomposition

surfaces: `record_relative`, `leave_window`, `install_window` in `tools/native_trace/hook.c`
inputs: a relative path; a leave; a tight `ulimit -v`; a kept lock with no table
gap: an instrument ends the build it watches

## Required Fix

A relative open and a leave need no more stack than an absolute open.

## Out of Scope

A stack the program itself overflows.

## Acceptance Test

A handler that opens a relative path on 8,192 bytes exits 0.
