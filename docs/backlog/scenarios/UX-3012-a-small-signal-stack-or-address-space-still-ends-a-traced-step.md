# UX-3012: a small signal stack or address space still ends a traced step

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 274's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/native_trace/hook.c` · capacity

**Guard:** `tests/unit/test_threads_that_open_at_once_lose_no_path.py`

**Invariant:** the hook never changes the exit of the program it watches.

## Motivation

Round 271 read 7,456 bytes as the smallest signal stack a leaving handler survives on (7,328 before), and 1 MiB more address space a
window (`ulimit -v 5000` worked before, 6,250 is needed). Since `UX-3008` an absolute path opens on 5,000 bytes, but a relative
one still needs its `PATH_MAX` buffer: exit 139 on 8,192 bytes, 0 from 10,000. A window whose lock is never given back, in a sandbox
with no table, writes a block for each open: 100,001 blocks for 5 paths opened 20,000 times.

## Decision

```text
Route:     1. A relative path is joined in one of 16 static pages, each taken by one exchange; with none free, on the stack
              as before, in a function of its own. `getcwd` writes into the same page, and the path is appended there.
           2. The hook formats by hand (`put`), for glibc's `snprintf` takes 1.3 KiB and may be the program's own; it reads `stat` into
              a smaller buffer. The libc names an open or a block used are loops of its own, `memcpy` too: binding one late takes
              2.7 KiB where the CPU has AVX-512, and a program may own it, unready before its constructors. (v1 linked it
              `-z now`; later ones called all, then `memcpy` alone, in the constructor: `UX-3010`'s 13, 29 and 37.)
           3. The writer's copy of the arena is one static buffer for the process, not one a window: taken by one
              exchange; who does not get it writes the arena itself and marks nothing. A fork child's window is 1 MiB less address space.
           4. A kept lock with no table: `UX-3010`'s 6.
Rejected:  joining straight into the arena: an opener without the lock has no arena; a page per thread (4 KiB of
             thread-local storage each, shared by a CLONE_VM child)
Files:     tools/native_trace/hook.c, tests/unit/test_threads_that_open_at_once_lose_no_path.py
Size:      ~60 lines of C, ~60 of tests
Guard:     tests/unit/test_threads_that_open_at_once_lose_no_path.py - a handler that opens a relative path, and one that leaves, on
           the smallest stack an absolute open lives on; more openers than pages
Mutation:  in the Outcome
Class:     product
Invariant: the hook never changes the exit of the program it watches.
Proof:     "is this page mine?" - the exchange that took it; a taker that never gives it back costs that page, and after 16 of
           them a relative open needs the stack it needed before.
Residual:  a window is still 1.3 MiB of address space, and `sent` one more for the process
Split:     with UX-3010
Question:  none
```

## Decomposition

surfaces: `record_relative`, `leave_window`, `install_window` in `tools/native_trace/hook.c`
inputs: a relative path; a leave; a tight `ulimit -v`; a kept lock with no table
gap: an instrument ends the build it watches

## Attacks

With `UX-3010`'s pass: its 6 and 9 are this row's. A suspect, two windows live in one memory sharing one copy, is answered by the exchange.

## Required Fix

A relative open and a leave need no more stack than an absolute open.

## Out of Scope

A stack the program itself overflows.

## Acceptance Test

A handler that opens a relative path on 8,192 bytes exits 0.

## Outcome (round 280, 2026-12-23) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

Bytes of signal stack past the kernel's own frame (some 3.4 KiB here, AVX-512), in steps of 64, `--trace-opens` on and off:

```text
                          main             here
a relative open           7,488 / 192      384 / 192
a leave                   4,160 / 3,712    1,280 / 1,280
```

`put` against `snprintf`: 0 differences in 3,000,000 random calls of the formats the hook uses.

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| always the stack; a page kept; the names bound late | `test_a_relative_path_and_a_leave_need_no_more_stack_than_an_absolute_path` |
| no page, no path | `test_more_openers_than_pages_lose_no_relative_path[page]` |
| libc's `snprintf`, `strlen` or `memcpy`; `memcpy` called at load | `test_a_program_that_opens_a_file_in_a_libc_name_of_its_own_lives` |
| linked `-z now` | `test_a_program_that_exports_an_ifunc_the_hook_calls_starts` |

**Deviation:** v1 linked the hook `-z now`; the code pass found that it ends a program that exports an IFUNC (exit 127), so the
hook calls no copy of libc's instead (`UX-3010`'s 37).
