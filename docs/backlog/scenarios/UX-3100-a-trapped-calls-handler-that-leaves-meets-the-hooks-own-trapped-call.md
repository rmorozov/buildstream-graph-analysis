# UX-3100: a trapped call's handler that leaves meets the hook's own trapped call

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 280's design pass, 2026-12-23, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_traps_handler_that_leaves_keeps_its_exit.py`

**Invariant:** the hook never changes the exit of the program it watches.

## Motivation

A seccomp filter traps `read`, `write`, `close`, `openat` or `writev`, and the program's SIGSYS handler calls `_exit(161)`. SIGSYS is blocked in
its own handler, the hook writes END or the window there by the same trapped call, and the kernel ends a program that blocks
a trap it has a handler for: exit 159 for 161, with `--trace-opens` off too. `UX-3010` answered it three ways and took each back: a
question about the handler, one about the filter and an unblocked SIGSYS each ended a program that main does not
(its Attacks 14 and 17 to 20).

## Decision

For this row and `UX-3102`: one cause, that the hook cannot tell a trap's handler from the other ways into its own calls.

```text
Amended:   v3. v1 wrapped `sigaction` and `signal` and ended or changed programs six ways (Attacks 1, 2, 5, 7, 8). v2 read any stack and asked
           the kernel which pages it may read: five Highs (11 to 16). v3 reads the main thread's stack alone and asks nothing for it.
Route:     1. The kernel lays the frame of the interrupted code above every frame of its handler. The hook looks for it from where the program called it,
              16 KiB at most, and on the main thread's stack alone: its end is AT_EXECFN's, read once from `/proc/self/auxv`, and all of it is
              there to read. On another stack nothing is read and all is as on main.
           2. Leaving (`_exit`, exit, exec) and a first window: a frame of a trapped call that END, a block or a new window makes too, with
              SIGSYS blocked now, whose siginfo says a filter's trap, or since which SIGSYS alone was blocked, is this trap's. Then no END, or no
              block and the loss is said through the table. The mask is asked for below such a frame alone.
           3. Only a frame that is there changes what the hook does; that none is there proves nothing (Attacks 20, 27 to 29), so a block that finds another
              goes one deeper as on main, on every stack. Past that it waits for the word, some 25 ms in the life of a process and its fork children,
              before it is refused: another process's soon goes (`UX-3102`).
           4. One page that the constructor maps and fork children share holds what is left of that wait and, without a table, a child's loss, which
              the next block says; none is written for it alone (`UX-3102`).
Rejected:  v1, v2; a jump known by the absence of a frame (`UX-3103`); a question about the handler or the filter (`UX-3010`, Attacks 17 to 20, and 3 here); interposing `syscall`
Files:     tools/native_trace/hook.c, tests/unit/test_a_traps_handler_that_leaves_keeps_its_exit.py, docs/design/areas/tools-native_trace.md
Size:      ~200 lines of C, ~400 of tests
Guard:     tests/unit/test_a_traps_handler_that_leaves_keeps_its_exit.py: five calls, four ways to leave, four ways to install, opens on and off,
           two windows, against the same program with no hook; traps within traps; three sharers; a child without a table
Mutation:  in the Outcome
Class:     product
Invariant: a program ends as it does without the hook, or as it did with the hook of main; a path it opened is in the log, or the log says one was lost
Proof:     "am I in a trap's handler?" - the siginfo and registers the kernel saved on this stack, and the mask now against the mask saved.
           "may this be read?" - the kernel's own end of the main stack. "would one more trap end the program?" - the thread's mask, from the kernel.
Residual:  as on main: a handler on another stack than the main thread's, one more than 16 KiB below its frame, one that rewrites the saved
             registers, one with neither SA_SIGINFO nor an empty `sa_mask`; a trap of `getpid`, `newfstatat` or `rt_sigpending`, made before
             the question or not known to it, or of `rt_sigprocmask` without SA_SIGINFO; a stack deeper than 32 MiB; a filter that traps several of the hook's calls; a jump that
             keeps SIGSYS blocked, or from ever deeper frames (`UX-3103`); an alternate stack above its thread's (`UX-3104`). New: a program that puts a guard page inside its own
             `main`'s frame, within 16 KiB above a coroutine that calls `_exit`, dies of the reading (Attack 12).
             A program whose own filter traps a call END makes, but not END's arguments, may leave no END, unsaid, where main leaves one
             (Attacks 21 to 23); its exit is its own. Without a table a child's loss after its family's last block is unsaid (on main that child dies).
Split:     one track, the session's own: hook.c is one function family
Question:  none
```

## Attacks

Breaker design pass on v1 (opus, 2026-12-24), with a prototype, **new Highs: 8**. "A:" is the answer; v2 is measured on the same reproducers.

1. High · unrun-mode · new · A `sigfillset` handler of another signal took main's care away from a raw SIGSYS handler: exit 159 for 0. A: v2.
2. High · ordering · new · What was known of the handler went stale (a raw install, `sigset`, a vfork child's reset): 159. A: v2, nothing is kept.
3. High · signal · new · `rt_sigaction`, which main never calls, under a filter that kills it: 159 in 6 of 6. A: v2, not called.
4. High · unrun-mode · new · The question about the mask asked at a relative open under a filter that traps it: 159. A: v2, 2.
5. High · identity · new · The hook's `signal` entered the program's own `sigaction`: a hang, or MemorySanitizer's end. A: v2.
6. High · ordering · new · The constructor's `dlsym` ran a program's or a preload's own before it was ready: 139. A: `UX-3101`.
7. High · identity · new · The entry function leaked through `sigset` and `__sysv_signal`, and crashed when put back: 139. A: v2.
8. High · unrun-mode · new · A handler of three arguments without SA_SIGINFO lost its context: 139. A: v2.
9. Medium · signal · new · A jump out of the hook's trapped call silenced every deeper frame, unsaid. A: said now; a residual.
10. Medium · unrun-mode · new · A trapped `kill` or `mmap` cost END and every path. A: v2, 3: only the calls it makes there.

Second pass, on v2: six new Highs, two Mediums.

11. High · unrun-mode · new · `_exit` asked for the mask where main asks nothing: 159 under a filter that kills that. A: v3, 2.
12. High · capacity · new · A guard page inside `main`'s frame, or a copied environment, ends the reading by SIGSEGV. A: the second by AT_EXECFN; the first a residual.
13. High · ordering · new · The page went between the question and the reading: 13 of 1,000. A: v3, no other stack is read.
14. High · signal · new · A block that a timer's block interrupted lost its word, and its trapped call ended the program. A: the word is kept.
15. High · identity · new · A program's own `_r_debug` was read as the loader's: 139. A: `UX-3101`, only where the loader is mapped.
16. High · unrun-mode · new · The question about a page is a call main never makes: killed, or believed. A: gone.
17. Medium · signal · new · A call that returned 0 read as a trapped `read`: END gone unsaid below `raise`, `kill`. A: v3, 2.
18. Medium · signal · new · The same refused half of a timer handler's blocks. A: v3, 3.
19. Low · ordering · new · The wait took 170 to 235 ms once. A: a tenth of it, about 25 ms.

Third pass, on v3: one new High, three Mediums, two Lows.

20. High · capacity · new · A handler with SA_NODEFER and 16 KiB of its own frames hid the trap's each time: the stack ended, 139. A: 16 times at most, then Attack 28's.
21. Medium · unrun-mode · new · A filter that traps some arguments of a call reads as one that traps the hook's: END gone unsaid. A: a residual.
22. Medium · signal · new · `raise(SIGSYS)` read as a trap. A: its siginfo is heard; without SA_SIGINFO a residual.
23. Medium · signal · new · A dead trap's frame, once every signal is blocked: END gone. A: a residual, with 21's filter alone.
24. Low · identity · new · A library's own `_r_debug` beside the loader, in the legacy layout: 139. A: the list must name the loader's own base.
25. Low · unrun-mode · pre-existing · A program started through the loader keeps `UX-3101`'s race. A: a residual there.

Fourth pass, on the answer to the third: two new Highs, both in v3 too.

26. High · unrun-mode · new · A vfork child was asked for its mask over its creator's window: 159. A: asked only where a block would be written.
27. High · capacity · new · Sixteen deep still ends a stack of 64 KiB, or 470 KB frames 8 MiB. A: a proof for a count, then Attack 28's.

Fifth pass, on that answer: two new Highs.

28. High · unrun-mode · new · A handler that rewrites the saved `rip` or `rcx` hides its frame, and the proof held at each level: 139. A: v3, 3: nothing is concluded from no frame.
29. High · unrun-mode · new · The same at the question about the mask, which was asked again with SIGSYS blocked: 159. A: the same.

Sixth pass, on the whole diff: one new High, two Mediums.

30. High · identity · new · Without a table one process's loss made another write where main does not: 159 under a filter that kills `openat`. A: by the next block alone.
31. Medium · signal · new · `UX-3104`'s cure, one above counts as one deeper, silenced a thread after two jumps, the second from a shallower frame. A: taken back.
32. Medium · scale · new · Each fork child paid the wait again: 1.28 s for 20. A: they share it.

Seventh pass, on that answer: one new High.

33. High · identity · new · The process that writes END made a block for a child's loss, by a `writev` its filter forbids: 159 in three cells. A: Attack 30's, as it stands now.

Lows, all gone with v1 but the last two: 64 bytes of the signal stack, one more frame in `backtrace`, `siginterrupt`; `sched=` is for a
process alone (`UX-3084`); a kernel that does not account is asked once, not eight times.

## Decomposition

surfaces: `write_trace_line`, `leave_window`, `hold_block` in `tools/native_trace/hook.c`
inputs: a trapped call whose handler leaves, for each of the five calls, opens on and off; the same with a jump that keeps SIGSYS blocked
gap: an instrument ends the build it watches

## Required Fix

Such a program keeps its exit, by no call the hook does not make today and with no change to the program's mask.

## Out of Scope

A filter that kills (`UX-3013`).

## Acceptance Test

For each of the five calls, opens on and off, a handler that leaves with 161 does; `UX-3010`'s 1,136 cells stay no worse than main.

## Outcome (round 286, 2026-12-24) — 🟢 Done

**Premise:** held. The hook now knows a trap's handler, on the main thread's stack, by the frame the kernel left there.

### The gap and the close, measured

```text
five calls x four ways to leave x four installs x opens on, off    main                 here
exit 161 kept, whole window                                        SIGSYS in 9 of 10    all, but as bare for an open in a trapped openat
2,592 cells of a handler's own calls (`cells.py`)                  -                    0 worse, 0 lose more, 124 end better
children that lose a path in the handler, `y kids 8`               exit 100             exit 0, the loss said
start and end of a process, us, bare 1,169                         1,576                1,538
```

The Decision went back twice and was narrowed four times: 33 attacks, 21 new Highs, all but one residual answered. What held in the end is a rule: a
frame that is there may change what the hook does, one that is missing never may.

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| no frame found; `_exit`, exit or the window does not ask | `test_a_handler_that_leaves_keeps_its_exit`, 4 to 12 cells |
| the siginfo not read; SIGSYS alone not read | the same, 10 and 12 |
| an open in the handler tries a block | the same, 2 |
| every call is taken for the hook's | `test_a_handler_of_a_trap_the_hook_never_meets_is_logged` |
| any mask will do | `test_a_signals_handler_that_leaves_has_its_end` |
| the mask not asked for; a sent SIGSYS taken for a trap | `test_a_sigsys_that_ends_nothing_has_its_end` |
| the mask always asked for; asked over a creator's window | `test_a_process_that_leaves_is_not_asked_for_its_mask` |
| the loss unsaid | `test_a_block_the_handler_could_not_write_is_said` |
| a found block's word cleared | `test_a_trapped_block_a_timers_block_interrupted_ends_no_program` |
| deeper without end; no end to the wait | `test_traps_within_traps_on_the_main_stack_end`, 4 each |
| one above the found block is one deeper | `test_a_trap_that_is_over_refuses_nothing[jumps]`, 2 |
| the calls of a new window not known | `test_a_child_that_opens_only_in_a_traps_handler_is_said`, 2 a call |

Green, so held by the breaker's programs alone: the question before a snapshot of another's window, the shared mark put back after a refused
write, the loader's own base in `_r_debug`.

**Deviation:** `UX-3103` and `UX-3104` were to close with it and stay open: each cure read a missing frame, or a block above, as proof. The verifier's `getpid`, `newfstatat` and `rt_sigpending` are residuals, as on main.
