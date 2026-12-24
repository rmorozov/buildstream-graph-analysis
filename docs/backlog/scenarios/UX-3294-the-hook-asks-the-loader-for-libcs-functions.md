# UX-3294: the hook still asks the loader for `open`, `fork` and the `exec` family

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** round 291, the breaker's pass over the join of UX-3101 and UX-3290 | **Serves:** R3, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

**Low:** `tools/native_trace/hook.c` · ordering

## Motivation

`resolve()` in `tools/native_trace/hook.c` calls `dlsym` at the program's first `open`, `fork` or `exec*`, and `dlsym` takes the loader's lock.
A library whose constructor waits for a thread that calls `open` hangs in `dlopen` under the hook, on main too. `UX-3101` made two
sharers wait for each other, but a fork child waits for nobody (`g_patience = 0`), so one that clones a sharer still hangs:

```text
hangs of a fork child with a sharer        no hook   main    here
first exec* calls                          0/1500    6/74    6/44
first opens                                0/1500    6/240   6/72
```

An `fopen` that a library defines as an ifunc is asked of `dlsym` too, and so is any where a linked library was loaded within 64 GiB of
its own base: both have the same faults.

## Decision

Route:     every wrapped name goes through `UX-3290`'s walk of the tables; the walk starts from the program's own `DT_DEBUG`, found by `/proc/self/auxv` as the hook starts, and stops behind libc
Rejected:  `_r_debug` by name, as now: a program that has its own ended with 139 at its first `fopen`, and would at its first `open`
Rejected:  `getauxval`, the first prototype's: a program's own answers for it (Attack 1)
Rejected:  the wait taken out: an ifunc, an object the walk cannot place and `pthread_create` of a glibc before 2.34 loaded late still ask `dlsym`
Files:     tools/native_trace/hook.c, tools/native_trace/prebuilt.py, tests/unit/test_the_hook_finds_every_wrapped_name_itself.py
Size:      about 60 lines
Guard:     a program whose `dlsym` aborts uses every name; a plugin whose constructor awaits a thread that does; 500 fork children with a sharer
Mutation:  each name asked of `dlsym`; `_r_debug` for `DT_DEBUG`; `getauxval`; the walk past libc; the list looked for at the first open
Class:     product
Invariant: a wrapper calls what `dlsym(RTLD_NEXT)` would answer, and takes no lock to find it
Proof:     "is this list the loader's": the kernel's own `AT_PHDR` names the program's headers, and the loader alone writes `DT_DEBUG` there; "may this object go": what is up to libc was there at the start and is never unloaded
Residual:  a program whose dynamic section is read-only, that has no `PT_PHDR`, or that starts with no /proc asks `dlsym` as before

## Attacks

Breaker design pass (opus, 2026-12-24) on a prototype, with both other rows of the round, **new Highs: 1**. "A:" is the answer.

1. High · identity · new · A program or a library of its own `getauxval` that opens `/proc/self/auxv` came back into the hook's first `open` without end: 139, or a hang under `pthread_once`; one that answers ~0: 139. A: no name is asked; the kernel's file is read by the raw calls the constructor makes already, about 10 µs a process.
2. An `LD_AUDIT` library that redirects `dlsym` alone is no longer followed. A: with no hook it is not either.

## Decomposition

surfaces: `resolve`, `resolve_unlocked`, `look_again` and `g_patience` in `tools/native_trace/hook.c`
inputs: a plugin whose constructor awaits a thread that calls `open`; a fork child with a raw `clone` on its storage; a program with its own `dlsym`
journey: capture

## Required Fix

Find every wrapped name as `UX-3290`'s wrappers find theirs, in the symbol tables of the objects after the hook (`resolve_unlocked`), and
take the wait out if nothing needs it. `pthread_create` of a glibc before 2.34 is in `libpthread.so.0`, which may not be loaded yet.

## Out of Scope

musl's own loader; a static binary.

## Acceptance Test

`test_the_hook_takes_no_loader_lock_at_a_programs_open`'s plugin calls `open` beside `fopen` and loads; the fork child's case ends in 500 of
500 runs. A mutation that asks `dlsym` for `open` reddens the first.
