# UX-3010: a handler that jumps out of the hook stops its thread's recording

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 274's breaker, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_open_is_recorded_whoever_is_in_the_hook.py`

**Invariant:** a path the program opened is in the log, or the log says a block or a path was lost.

## Motivation

A signal handler that `siglongjmp`s while the hook is at work leaves `g_in_hook` set, and that thread records nothing more; since
`UX-3003` it can keep the window's lock too, which costs a block an open. A 300 us `ITIMER_REAL` whose handler jumps, 15,100 opens,
4 runs: 52,410 of 60,400 paths gone, 57,448 before `UX-3003`, all with `dropped=0`. `UX-1786` has the same flag with a killed child.

A SIGSYS handler entered from the hook's own `writev`, under a filter that traps it, also runs with every other signal held
(`UX-3002`): one that execs hands the mask on, `SigBlk fffffffffffbfa27`, and one that jumps keeps it.

## Decision

```text
Amended:   v4, after two code passes with new Highs (`UX-1905`): 5 asked the kernel for SIGSYS's handler, then for a filter, and let
           SIGSYS in; each question ended a program that main does not. v2, after the design pass: 4 asks with the log's own
           flags and believes only a refusal; nothing is mapped (`UX-3012`).
Route:     Three rows, one cause: `g_in_hook` skips an open, unsaid, whenever anybody on this thread-local storage is in the
           hook. It was there so the hook's own opens are not recorded, and they are raw system calls since UX-3009. So:
           1. The flag goes. An open is always recorded: a handler's, a sharer's, one after a jump. Whoever finds the
              window's lock held writes a block of one line, as a thread does since UX-3003. Nothing else in the hook may be
              entered twice: `sent`, the END line's static buffers belong to the lock's holder and to the END's winner.
           2. The cached cwd goes with it (`t_cwd`, the generation, `chdir` and `fchdir` interposed): it is per thread-local
              storage too, so a sharer's directory is joined to its creator's path. A relative open asks `SYS_getcwd` each time.
           3. A block is written with the async signals held from before the log is opened until it is closed, the window
              emptied and its lock given back: a handler that jumps finds no descriptor left open, no lock kept, no half-said
              counter. The lock is not held on the way in, so the only place a jump can keep it is the append, some 50 ns.
           4. Before the hold each call the block makes is asked once in a form that does nothing: `openat("")` with
              the log's flags, `write(-1, NULL, 0)` or `writev(-1, NULL, 0)`, `close(-1)`. A filter that traps the call enters its handler there, under the
              program's own mask, so one that jumps or execs keeps no signal held. An `openat`
              or a write that answers anything but -1 is the filter's: no block. `close` is asked and its answer ignored.
           5. A block knows the one it finds itself in by that one's frame (`t_in_block`, thread-local, volatile, set before the first call).
              A new frame no lower than the old one is past a jump: the old block is over. A lower one is a handler that interrupted
              it, or another process on this storage: it goes one deeper and no further. In both, a thread that has SIGSYS
              blocked may be a trap's handler or past its jump, and the kernel would end the program at one more trap: no block. Nor
              where the block found was asking for or changing the mask. The loss goes to `dropped` and to a slot of the
              sandbox's table, which the next block says as it says the refused file. A process that leaves is
              refused nothing, as before this row. No call is made that the hook did not make already, and no mask is changed to ask.
           6. A path written alone is marked in the window's own hashes once its block has landed, so without a table it is
              one block a path, not one an open. A hash's low bit says which: in the log (trusted always), or in the arena
              (trusted while `left` is 0). The mark is a CAS on an empty cell within 64 probes; a refill wipes it.
Rejected:  clearing the flag on a timer or by the stack's address (an alternate stack compares with nothing); a flag keyed by tid
             (a call per open, and a jump still leaves it set); wrapping `siglongjmp` (every Lua and Guile error pays,
             and a C++ throw is not caught); the holder's tid in the lock (a nested handler and a jumped one look the same);
             holding signals round every append (two calls an open)
Files:     tools/native_trace/hook.c, tests/unit/test_an_open_is_recorded_whoever_is_in_the_hook.py,
           tests/unit/test_the_capability_census_discriminates.py, docs/design/areas/tools-native_trace.md
Size:      ~150 lines of C, ~250 of tests
Guard:     tests/unit/test_an_open_is_recorded_whoever_is_in_the_hook.py - a 300 us timer whose handler jumps, absolute and relative,
           with and without a table; a CLONE_VM child beside its creator; a filter that traps `writev` with a handler
           that jumps or opens a file; a handler with no filter; the mask and the open descriptors afterwards
Mutation:  in the Outcome
Class:     product
Invariant: a path the program opened is in the log, or the log says a block or a path was lost. The hook leaves the program's signal
           mask, descriptors and exit as they would be without it
Proof:     "is this path recorded?" - its hash, stored by the lock's holder after its line, or by anybody after its block landed.
           "is the block I find over, or beneath me?" - the two frames' order on the stack, then the kernel's mask for this thread.
           "is the lock free?" - its one exchange; a kept one costs a block a path and no path.
           "what is the cwd?" - the kernel's answer to this caller, in this call.
Residual:  a jump in the append keeps the lock for good: one block a path from there. A trapped `rt_sigpending` or
             `rt_sigtimedwait` (only past `ulimit -f` or with SIGXFSZ blocked) still runs its handler with the mask held.
             A program that jumps out of a block and has SIGSYS blocked, or that opens only from deeper frames after two such jumps,
             writes no block until it leaves; more than two processes on one storage may refuse each other's: `dropped` says each.
             A trap in a call of the hook's as it leaves, met in the handler of another, ends the program as on main (`UX-3100`). An async `kill -SEGV` whose handler jumps out of a block keeps its mask.
             `getcwd` is made at every relative open, so a filter set after the first that kills it ends the step (`UX-3013`).
Split:     one track, the session's own: hook.c is one function family
Question:  none
```

## Decomposition

surfaces: `open`, `record_path` in `tools/native_trace/hook.c`
inputs: a handler that jumps while the flag is set, and while the lock is held
gap: a path is lost and nothing says so

## Attacks

Breaker design pass on v1 of the four Decisions (opus, 2026-12-23), with a prototype of its own, **new Highs: 4**. "A:" is the answer.

1. High · unrun-mode · new · A handler that returns is entered at the asked call and again at the real one, where the word is 0: an open
   there that needs a block dies (exit 159, 139 with SA_NODEFER). A: 5.
2. High · signal · new · The word is `g_in_hook` again: a timer that jumps leaves it set, and with any SIGSYS handler 37 to 788 of 40,000
   paths are logged. A: 5.
3. High · unrun-mode · new · A filter that traps only a writable `openat` is not met by the asked one. A: the log's own flags.
4. High · unrun-mode · new · `getcwd` at each relative open, where main made one a `chdir`: a filter that kills it. A: Residual, `UX-3013`.
5. High · unrun-mode · pre-existing · The program's own trapped `read`, `write`, `close`, `openat` or `writev`, whose handler leaves: exit 159
   for its 161, with opens off too. A: as on main, `UX-3100`; the answers to it were 14, 17 to 20.
6. Medium · unrun-mode · new · A program that owns `snprintf` and opens a file in it recurses without end. A: formatted by hand.
7. Medium · ordering · new · gcc drops the stores to a plain word, for glibc calls `syscall` a leaf. A: volatile.
8. Medium · identity · new · After a chroot `getcwd` answers `(unreachable)/dir`. A: counted in `dropped`.
9. Medium · capacity · new · Every jump in a relative open leaks a mapped page. A: nothing is mapped, `UX-3012`.
10. Medium · identity · pre-existing · A handler that sets no result makes `openat` "return" 257, and the hook closes the program's 257. A: 4.
11. Low · failed-write · new · The asked calls leave their `errno`. A: a block puts it back.
12. Low · unrun-mode · new · A list of `SYS_` names misses the calls made through libc. A: the guard reads the library's own symbols too.

Breaker code pass on `dc682e224` (opus, 2026-12-23), **new Highs: 2**, all answered and each an input of the guard:

13. High · unrun-mode · new · `-z now` makes the loader refuse a program that exports an IFUNC the hook calls: exit 127. A: `UX-3012`'s 2.
14. High · signal · new · SIGSYS blocked with a handler and no filter: no END, no block, unsaid; a daemon in `sigwait`, a `clang` started
   with every signal blocked. A: 5.
15. Medium · signal · new · A timer's jump and an SA_NODEFER handler, no filter: 4 to 616 of 40,000 paths, no END. A: 5.
16. Medium · unrun-mode · new · A program that owns `strlen` and opens a file in it recurses without end. A: measured by hand.

Second code pass, on `b6001e538` (the same reader), **new Highs: 4**; its 1,136 cells of filter, handler and mask, bare, main and here,
are the measure of 5 since. A: 5 v4, for all but 23:

17. High · signal · new · SIGSYS let in delivers one the program held back and pending: exit 131 for 0.
18. High · unrun-mode · new · `prctl`, which main never calls, under a filter that kills it: exit 159 for 0.
19. High · unrun-mode · new · A trapped `rt_sigprocmask` whose handler opens a file: the question about the mask came before the word was set.
20. High · unrun-mode · new · `rt_sigaction`, which main never calls, under a filter that kills it: exit 159 for 0.
21. Medium · signal · new · A plain `longjmp` out of a block leaves SIGSYS let in.
22. Medium · unrun-mode · new · A handler that leaves from END's trapped call: every path lost, unsaid.
23. Medium · identity · new · Two processes on one storage refuse each other's blocks under any filter. A: 5 v4; more than two, a residual.

## Required Fix

The thread goes on recording, or the log says it stopped, and it keeps its own signal mask.

## Out of Scope

A handler that never returns nor jumps.

## Acceptance Test

The timer case loses no path that the log does not count.

## Outcome (round 280, 2026-12-23) — 🟢 Done

**Premise:** held, and wider than filed: relative opens lost as many, and a filter's jump left the program with its signals blocked.

### The gap and the close, measured

4 CPUs; a 300 us timer whose handler jumps, 4 runs of 15,100 opens a line, the reader's paths against the opens that returned:

```text
                                               main                          here
absolute, with a table / without               44,230 / 57,726 lost          0 / 0
relative, with a table / without               58,746 / 50,151 lost          0 / 0
                                               of some 60,000, dropped=0     dropped=0, no descriptor left open
a trapped `writev` whose handler jumps         exit -31, SIGALRM blocked     exit 0, not blocked
a SIGSYS handler that opens, or a filter       no cell of 1,136 (16 calls, 7 handlers, 3 masks) ends worse than on main
example 06, cmake, from a cold cache           2,067 lines, 1,086 blocks     the same, 27 random names aside; 43.4 s, 47.3 s
```

A jump in the append itself keeps the lock: such a run writes up to 14,900 blocks of a line where another writes one.

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| the flag back; signals not held | `test_a_handler_that_jumps_out_of_the_hook_loses_no_path`, 2 to 4 cells and more |
| nothing asked first; asked without the log's flags; any answer believed | `test_a_trapped_block_leaves_the_mask_..`, 2 to 4 cells; the first `.._execs_with_the_programs_own_mask` too |
| SIGSYS not let in; END composed outside a block; never a filter | `test_a_handler_of_a_trapped_call_leaves_with_its_own_status`, 5 to 9 cells |
| SA_NODEFER not read; a lost block unsaid | `test_a_handler_of_a_trapped_call_opens_files_and_returns` |
| a filter taken for granted; the word kept past the proof | `test_a_sigsys_handler_that_is_never_entered_silences_nobody[SA_NODEFER]` |
| no mark in the window | `test_a_kept_lock_costs_a_block_a_path_and_not_one_an_open` |
| any filled cell trusted | `test_every_path_is_in_the_log`, in 5 of 8 runs |

**Deviation:** an open costs more: PERF
**Deviation:** one mutation races and is red in most runs, not each. The Residual is in the Decision: a program under a
filter that jumps out of a block and has a SIGSYS handler that could be running writes no block again.
