# UX-3101: two processes on one storage can hang in the loader's lock at their first open

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 280's breaker, 2026-12-23, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_two_first_opens_on_one_storage_end.py`

**Invariant:** the hook never changes the exit of the program it watches.

## Motivation

The hook looks up libc's `open` at a program's first call of it, through `dlsym`, which takes the loader's lock. Two processes made by a raw
`clone(CLONE_VM)` without `CLONE_SETTLS` share the thread's identity that lock is owned by, and when both make their first open at once one
waits for ever: 0 of 60 runs bare, 2 on main, 3 here. A child made by `vfork` cannot, for its creator waits.

## Decision

```text
Route:     each first lookup is as on main, but one at a time: the hook takes a flag of its own around its `dlsym`, and one that finds it taken
           looks again, some 25 ms at most in the life of an image, then calls `dlsym` as main does; a fork child waits for nobody.
Rejected:  every name looked up in the constructor, by glibc's `dlsym` alone, known by the loader's list: a library whose constructor starts a
           thread inside `dlopen` that waits for `main` hung at its start, and `dlerror()` lost a library's message (pass nine, 37 and 39);
           a raw `openat` in place of libc's: another preload after this one would be passed over, and `open` is a cancellation point
Files:     tools/native_trace/hook.c, tests/unit/test_two_first_opens_on_one_storage_end.py
Size:      ~15 lines of C
Guard:     two processes on one storage, their first opens at once, 500 runs of one name and 500 of two
Mutation:  in the Outcome
Class:     product
Invariant: the hook calls into the loader where main's does, and nowhere else
Proof:     "is another of the hook's lookups in the loader?" - the flag, taken by an exchange; "may I go on without it?" - always, after the wait
Residual:  a holder that is off the CPU for longer than the wait, and a program's own `dlsym`, race as on main; a lookup that a jump leaves, or that
             itself opens, costs the wait once, which a shorter deadline sees (42)
Split:     one track, with UX-3084
Question:  none
```

## Attacks

Breaker, pass nine on round 286's head (2026-12-24), numbered after `UX-3100`'s:

37. High · ordering · new · The constructor's lookups wait for a loader's lock that a library's thread holds until `main`: a hang, 3 of 3. A: no lookup
    before the program's own first call.
39. Medium · ordering · new · They emptied `dlerror()` before `main` read it. A: the same.

Pass ten, on the answer to these; passes ten to twelve found no High here:

42. Low · capacity · new · A program whose own `dlsym` opens, raises, jumps or forks in a lookup, under a timer of 12 ms that ends it: the wait
    outlasts the timer, signal 14 in 2 of 2 each, main 0. A: a limit, in the Outcome.

## Decomposition

surfaces: `resolve` in `tools/native_trace/hook.c`
inputs: a first open from two processes on one storage at once, of the same name and of two names
gap: an instrument hangs the build it watches

## Required Fix

Two of the hook's lookups never meet in the loader.

## Out of Scope

A program whose own calls to `dlsym` race.

## Acceptance Test

Two such processes making their first opens at once end in 1,000 of 1,000 runs.

## Outcome (round 286, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

```text
two processes on one storage, first opens at once     bare         main                 here
one at a time                                         0 hung       14 and 15 of 600     0 of 1,000; 0 of 600 with opens off
eight at a time, 4 CPUs                               -            15 of 600            0 of 1,000
```

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| no wait; no flag | `test_two_first_opens_at_once_end`, both |
| no end to the wait | `test_a_program_that_readies_its_own_dlsym_ends[and opens within it]`, both |
| a name looked up in the constructor | `test_a_program_that_readies_its_own_dlsym_ends`, all 4 |

**Limit:** a program that interrupts its own lookup and has a deadline under 25 ms may meet it (Attack 42); it does not on main.

**Deviation:** the first cure, in the constructor, was attacked and taken back.
