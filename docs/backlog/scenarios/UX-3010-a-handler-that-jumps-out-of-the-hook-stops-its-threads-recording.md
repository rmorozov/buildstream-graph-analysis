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
Amended:   (v3, after the code pass: 2 new Highs.) 5 asks whether a filter is there. (v2, after the design pass: 4 new Highs.) 5 reads the signal mask before the flag; 4 asks with the log's own flags
           and believes only a refusal; nothing is mapped (`UX-3012`).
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
           5. Nothing is called where a trapped call could end the program: SIGSYS blocked, for the kernel ends a program that blocks
              a trap it has a handler for. So where SIGSYS has a handler and is blocked, it is let in for the asked calls. A block that finds
              `t_in_block` set and a handler that could be running (SIGSYS blocked, or SA_NODEFER) is that handler's, or
              past a jump out of a block: `prctl(PR_GET_SECCOMP)` tells which, for with no filter there was no trap. With one, no block:
              the loss goes to `dropped` and to a slot of the sandbox's table, which the next block says as it says the
              refused file. END's composing is in a block too, for it reads `/proc`.
              `t_in_block` (thread-local, volatile): set before the first call, put back before the signals are released.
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
           that jumps, execs, opens a file; a handler with no filter; the mask and the open descriptors afterwards
Mutation:  in the Outcome
Class:     product
Invariant: a path the program opened is in the log, or the log says a block or a path was lost. The hook leaves the program's signal
           mask, descriptors and exit as they would be without it
Proof:     "is this path recorded?" - its hash, stored by the lock's holder after its line, or by anybody after its block landed.
           "may a trap end the program here?" - the kernel's own mask, handler and filter for this thread, asked at each block.
           "is the lock free?" - its one exchange; a kept one costs a block a path and no path.
           "what is the cwd?" - the kernel's answer to this caller, in this call.
Residual:  a jump in the append keeps the lock for good: one block a path from there. A trapped `rt_sigpending` or
             `rt_sigtimedwait` (only past `ulimit -f` or with SIGXFSZ blocked) still runs its handler with the mask held.
             A program under a filter that jumps out of a block, by any handler, and has a SIGSYS handler that could be running writes
             no block again: `dropped` and the table say so, if the sandbox writes another. An async `kill -SEGV` whose handler jumps out of a block keeps its mask.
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
   there that needs a block dies (exit 159, 139 with SA_NODEFER). A: 5 reads the mask.
2. High · signal · new · The word is `g_in_hook` again: a timer that jumps leaves it set, and with any SIGSYS handler 37 to 788 of 40,000
   paths are logged. A: 5; the word alone decides nothing.
3. High · unrun-mode · new · A filter that traps only a writable `openat` is not met by the asked one. A: the log's own flags.
4. High · unrun-mode · new · `getcwd` at each relative open, where main made one a `chdir`: a filter that kills it. A: Residual, `UX-3013`.
5. High · unrun-mode · pre-existing · The program's own trapped `read`, `write`, `close`, `openat` or `writev`, whose handler leaves: exit 159
   for its 161, with opens off too. A: `_exit` and the destructor ask 5 first.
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
   with every signal blocked. A: 5 v3.
15. Medium · signal · new · A timer's jump and an SA_NODEFER handler, no filter: 4 to 616 of 40,000 paths, no END. A: 5 v3.
16. Medium · unrun-mode · new · A program that owns `strlen` and opens a file in it recurses without end. A: measured by hand.

## Required Fix

The thread goes on recording, or the log says it stopped, and it keeps its own signal mask.

## Out of Scope

A handler that never returns nor jumps.

## Acceptance Test

The timer case loses no path that the log does not count.
