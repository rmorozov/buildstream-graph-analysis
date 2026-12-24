# UX-3100: a trapped call's handler that leaves meets the hook's own trapped call

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 280's design pass, 2026-12-23, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

**Invariant:** the hook never changes the exit of the program it watches.

## Motivation

A seccomp filter traps `read`, `write`, `close`, `openat` or `writev`, and the program's SIGSYS handler calls `_exit(161)`. SIGSYS is blocked in
its own handler, the hook writes END or the window there by the same trapped call, and the kernel ends a program that blocks
a trap it has a handler for: exit 159 for 161, with `--trace-opens` off too. `UX-3010` answered it three ways and took each back: a
question about the handler, one about the filter and an unblocked SIGSYS each ended a program that main does not
(its Attacks 14 and 17 to 20).

A fork child that opens only in such a handler and exits there loses its paths too, and with no sandbox table nothing says so (from `UX-3102`).

## Decision

None yet. Round 286 built three designs and took the last one out of its pull request after eight breaker passes and 22 new Highs:

- v1 wrapped `sigaction` and `signal`; v2 read any stack and asked the kernel which pages it may read.
- v3 looked on the main thread's stack alone, within 16 KiB, for the frame the kernel saves below a handler, read which call was trapped
  and whether SIGSYS was blocked since, and then wrote no END or window. It cured 124 of 2,592 cells and made none of those worse, but a
  call that returned 0 looks like a trapped `read`, so the hook asked for the mask, or refused a window, below any signal (Attack 34).

What a next design has to meet: only evidence that is there may change what the hook does; no call, and no block, where main makes none; no path
kept by main goes missing unsaid (Attacks 35, 36); no memory is read that a program may have taken away (Attack 12).

Round 302 built nothing here and found why the three designs could not meet this list. A filter that traps every `write`, and one that traps
`write` to one descriptor, leave the same frame in the handler, and main ends the first and records the second:

```text
filter traps          no hook   main                   what the frame says
every write           161       159, no END            write trapped
write to fd 77 alone  161       161, END in the log    write trapped
```

So a hook that reads the frame and then writes nothing loses the second one's END, and one that writes ends the first (Attacks 21, 36). A child
settles it: made by `clone` with no shared memory, it makes the writes, the kernel ends it alone where they are trapped, and the program leaves with
161 (measured, `write`). A `clone` is a call main does not make, so a next design makes it only where the frame holds the trap's own `siginfo`
(SA_SIGINFO; not Attack 34's return value). What is unsolved is Attack 12, reading that frame where a page may be gone, with no call to ask first.
No build has been seen to meet this row; `bga doctor` names the calls.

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

Eighth pass, on what changed after it: one new High, one Medium. The answer to all three is that v3 is taken out. (37 to 40
are in `UX-3101` and `UX-3102`.)

34. High · unrun-mode · new · A call that returned 0 has `read`'s number: below any signal a new window asked for the mask, where main asks
   nothing: SIGSYS for 7 under a filter that kills or traps that; 46 of 1,296 cells of a fork child's first open in a handler.
35. Medium · signal · new · The same refused a new window the hook could have written, with no filter at all: the path lost, said by `dropped`, or
   unsaid where the handler leaves by `_exit`.
36. Medium · signal · new · A filter that traps `openat` or `writev` by an argument the hook never passes: a child's path lost unsaid, 12 cells, in
   the seventh pass's code too. Main logs it.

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

For each of the five calls, opens on and off, a handler that leaves with 161 does; `UX-3010`'s 1,136 cells and a fork
child's first open in a signal's handler stay no worse than main; a child without a table has its loss said.
