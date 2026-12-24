# UX-3490: a trapped open that its handler answers with 0 makes the hook read the program's stdin

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** round 302, the breaker's design pass on UX-3043, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

**Invariant:** the hook never waits for what the program may be sent.

## Motivation

A seccomp filter traps `openat` and the program's handler answers 0 for the kernel. The hook takes the 0 for a descriptor and reads it at END, so a
program whose stdin is held open and empty hangs as it exits. On main at `c46febe79` too:

```text
$ ans0 0 6 0<>fifo        no hook 0    main 124 (5 s)    round 302's hook 124
```

`frame_argv` and `read_proc` in `tools/native_trace/hook.c` both read what such an open returned; which of the two hung was not traced.

## Decomposition

surfaces: `frame_argv`, `read_proc`, `proc_state` in `tools/native_trace/hook.c`
inputs: a handler that answers 0, with stdin a held FIFO, a terminal, closed

## Required Fix

An answer the kernel did not give is not read from: the hook tells its own descriptor from the program's by a call it already makes, or reads nothing.

## Out of Scope

A handler that answers with another of the program's own descriptors.

## Acceptance Test

The program above ends with 0 under the hook; one whose stdin is closed at its start still has its command line recorded.
