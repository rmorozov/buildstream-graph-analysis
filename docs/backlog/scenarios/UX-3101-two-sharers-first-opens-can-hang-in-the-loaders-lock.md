# UX-3101: two processes on one storage can hang in the loader's lock at their first open

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 280's breaker, 2026-12-23, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_traps_handler_that_leaves_keeps_its_exit.py`

**Invariant:** the hook never changes the exit of the program it watches.

## Motivation

The hook looks up libc's `open` at a program's first call of it, through `dlsym`, which takes the loader's lock. Two processes made by a raw
`clone(CLONE_VM)` without `CLONE_SETTLS` share the thread's identity that lock is owned by, and when both make their first open at once one
waits for ever: 0 of 60 runs bare, 2 on main, 3 here. A child made by `vfork` cannot, for its creator waits.

## Decision

```text
Route:     the constructor looks up every libc name the hook forwards to but two, by the `dlsym(RTLD_NEXT)` each first call made; the lazy
           lookup stays for an open made before the constructor, and where the `dlsym` the hook is bound to is not libc's: a program's or another
           preload's own may not be ready yet (`UX-3100`, Attack 6). Whose it is, the loader's own list says (`_r_debug`),
           read only where the loader is mapped and names its own base, for a program may own that name (`UX-3100`, Attack 15).
           musl has no such list; its lookup takes a shared lock, and stays at the first call.
Rejected:  a raw `openat` in place of libc's: another preload after this one would be passed over, and `open` is a cancellation point
Files:     tools/native_trace/hook.c, tests/unit/test_a_traps_handler_that_leaves_keeps_its_exit.py
Size:      ~45 lines of C
Guard:     two processes on one storage, their first opens at once, 500 runs of one name and 500 of two
Mutation:  the lookups gone from the constructor
Class:     product
Invariant: no open, exec or fork of the hook's takes a lock of the loader's
Proof:     "is the name known?" - a pointer written before `main`, by the only thread there is
Residual:  with a `dlsym` of another's, no `/proc`, or a program started through the loader, the race stays as on main. `execveat` and `pthread_create` are looked up at their first call still: a libc without them (glibc before 2.34) would have the
           loader call the program's `malloc` in the constructor.
Split:     one track, with UX-3100
Question:  none
```

## Decomposition

surfaces: `resolve`, `bst_trace_start` in `tools/native_trace/hook.c`
inputs: a first open from two processes on one storage at once, of the same name and of two names
gap: an instrument hangs the build it watches

## Required Fix

No lock of the loader's is taken in an open: the four names are looked up before the program runs, or without one.

## Out of Scope

A program whose own calls to `dlsym` race.

## Acceptance Test

Two such processes making their first opens at once end in 1,000 of 1,000 runs.

## Outcome (round 286, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

```text
two processes on one storage, first opens at once     bare         main                 here
600 runs                                              0 hung       14 and 15 hung       -
1,000 runs                                            -            -                    0 hung
```

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| the lookups gone from the constructor | `test_two_first_opens_at_once_end`, both, and the three sharers |
| `dlsym` trusted, whoever's it is | `test_a_program_that_readies_its_own_dlsym_starts` |
| `_r_debug` trusted, whoever's it is | the same, `[and _r_debug]` |

**Deviation:** none; the constructor reads `/proc/self/auxv`, three calls more at each start.
