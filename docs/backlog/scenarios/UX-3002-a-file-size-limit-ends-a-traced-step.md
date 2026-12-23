# UX-3002: a file size limit ends a traced step

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-2680`'s design pass, round 271, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_size_limit_on_the_log_ends_no_step.py`

**Invariant:** no write of the hook's changes what the program it watches is sent, or its exit.

## Motivation

A recipe under `ulimit -f` runs with that limit on the hook's log too. Once the log is past it, the hook's own write raises
SIGXFSZ in the program it watches: a 2,000,000-byte log, `ulimit -f 1024`, `cat dep1` exits 153 before it prints a byte, and 0
without the hook. Sizing the shared path table past the limit does the same.

## Decision

```text
Amended:   (v2, after the design pass.) Every signal is blocked, not SIGXFSZ alone: a handler inside the section could
           `longjmp` or exec with the mask.
           (v3, after the hook's own walk.) Not SIGSYS, SIGSEGV, SIGBUS, SIGILL, SIGFPE and SIGTRAP: the kernel ends a
           program that blocks one a seccomp trap or a fault raises, and a filter may trap `writev`.
Route:     Every write of the hook's to the log, and the table's `fallocate`, runs with signals blocked in its thread. The kernel
           sends that signal to the writing thread alone, so on EFBIG it is taken back with a zero `rt_sigtimedwait`, then
           the thread's mask is put back. One that was pending before, in a program that blocks it, is left: it is looked
           for only when the old mask held it. Raw calls, no name a program may own. The record is refused as on a full
           disk, `UX-2680`'s file and stub included.
Rejected:  Reading the limit first: another process appends between the reading and the write, and a shell that sets its own
           `ulimit -f` is past the constructor. Wrapping `setrlimit`: a name a program may own, and `prlimit` from outside.
           Blocking only under a finite limit: the same two.
Proof:     two more calls a write, `rt_sigprocmask` twice. A filter that kills on them and allows openat, writev, getppid and
           getrusage would end a step; libmagic's allows both signal calls and neither `prlimit64` nor `sigpending`.
```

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
