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
