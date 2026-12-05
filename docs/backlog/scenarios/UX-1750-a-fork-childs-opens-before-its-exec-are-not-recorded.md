# UX-1750: a fork child's opens before its exec are not recorded, so a shell's `cmd < F` loses F

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 200's breaker pass on `UX-1660`, 2026-12-05 | **Serves:** R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`write_opens_before_exec` (`tools/native_trace/hook.c`, `UX-1550`) writes the open window only when
`getpid() == g_pid`, and `g_pid` is set once in the constructor. A fork or vfork child is not the window's
owner, so what it opens between the fork and its exec is dropped with its image. Reproduced with the hook built
in the container: `bash -c "/bin/true > F; :"`, `dash -c` and a C `fork`+`open`+`execl` record neither F nor the
child's open (a `< F` redirect is the same `open` in the same child, not run); the OPENS records hold `/usr/bin/true` and the parent's paths only. A redirect is how a shell
recipe feeds a file to a tool, so declared-vs-used can call a read input unused.

## Decomposition

surfaces: `tools/native_trace/hook.c` (the fork child's window: reset at fork, owned by the child)
guards: a hooked `sh -c "cat < F"` records F under the child; a fork child that does not exec; a vfork child
track: judgement — reset the window in a `pthread_atfork` child handler (the parent's pending paths are not
the child's) or re-own it on the first open after a pid change, and what a vfork child may touch

## Required Fix

A fork child's opens before its exec are written once, under the child's pid, and the parent's pending opens are
not written twice.

## Out of Scope

The destructor path; `--trace-opens`' other limits.

## Acceptance Test

A hooked `sh -c "cat < F"` records F exactly once. Mutation: drop the child's re-own (red).

## Outcome
