# UX-3003: threads that open files at once lose paths unsaid

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-2680`'s design pass, round 271, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_threads_that_open_at_once_lose_no_path.py`

**Invariant:** a path the program opened is in the log, or the log says a block or a path was lost.

## Motivation

`record_open` in `tools/native_trace/hook.c` takes a slot and an arena offset with plain reads, so two threads write over one
another. Threads that each open distinct files, 20 runs, every one with a loss and every record `dropped=0`:

```text
4 threads x 1,000 files    9,090 of 80,000 paths gone
8 threads x    40 files    1,036 of  6,400 paths gone (one window, no flush)
```

A dependency only a multi-threaded linker or indexer reads can then be called unused. `flush_open_window` also empties what
another thread added since the block was copied.

## Decision

```text
Amended:   (v2, after the design pass.) `left` counts the threads that are leaving, a hash is trusted only while it is
           zero, a counter moved past the leaving write is said by a block of its own, and an opener looks 200 times before
           it goes without the window.
           (v3, after the code pass.) The hook's own calls are raw: libc's are where a cancelled thread ends (`UX-3009`).
Route:     One try-lock a window. Whoever holds it appends, or writes a full window and empties it. Whoever does not get it in
           200 looks (an append is over sooner) writes its own path as a block of one line under the window's identity, as a snapshot does: the reader takes
           the largest counters and the union of paths. Nobody waits; a holder that never comes back (a vfork child
           killed there) costs one short write per new path, per open without a table, and no path. A path already in the window's hashes or the
           sandbox's table is not written again; a hash is stored after its line.
           Leaving (exec, `_exit`, the destructor): `left` is set first, then the window is written, under the lock if it is
           free and as a snapshot if not. An appender reads `left` after it published its line, and with it set writes the
           line itself: either the leaver's copy holds it or its own block does (both sequentially consistent).
           `sending` goes: only the holder uses the second buffer.
Rejected:  A lock-free arena (fetch_add for the space, a flag a line): a flush must know every reserved line is finished, and
           one that never is must be waited for or lost. A window a thread: 2 MiB each, and a thread's end to catch.
           Counting a lost race in `dropped`: it withholds every verdict of a threaded linker's element.
Proof:     the two runs in the Motivation lose nothing in 20 of 20; one thread's opens cost an exchange and a store more.
```

## Decomposition

surfaces: `record_open`, `flush_open_window` in `tools/native_trace/hook.c`
inputs: threads in one window, across a flush, at exit; a vfork child sharing the window; a holder killed or stopped anywhere
gap: a path is lost and nothing says so

## Required Fix

Every path two threads open at once is logged, or counted in `dropped`. Nothing waits on another thread (`UX-1788`).

## Out of Scope

A signal handler's opens during the hook's own work.

## Acceptance Test

The two runs above lose no path that `dropped` does not count, 20 of 20. A mutation back to the plain offset reddens it.

## Attacks

Breaker design pass, round 274 (opus, 2026-12-23). "A:" is the answer.

1. Medium · ordering · new · Two threads leave, one's failed exec clears the flag for both. A: `left` is a count.
2. Medium · ordering · new · A second thread trusts a hash whose line is not safe yet. A: a hash is trusted only while `left` is 0.
3. Medium · ordering · pre-existing · Counters moved after the leaving write are never said. A: a block of their own.
4. Medium · unrun-mode · new · A filter that kills `writev` is met by a contended open, not at the exit. A: residual, below.
5. High · capacity · pre-existing · The two path buffers end a handler on a small stack. A: `UX-3008`.

## Outcome (round 274, 2026-12-23) — 🟢 Done

**Premise:** held; `UX-1749` had kept the case out of its walk.

### The gap and the close, measured

```text
                                              main                        here
4 threads x 40,000 files, paths logged        122,000-129,000 of 160,000  160,000, in 27,000-31,000 blocks
  wall                                        143-193 ms                  150-200 ms
1 thread, 200,000 opens, median               143 ms                      164 ms (0.1 us an open)
16 threads with vfork children, 384,000 opens                             0 lost, no torn line
a make -j8 of 301 objects and three linkers   1,041 paths, 2.61 s         1,041 paths, 2.62 s
example 06, cmake, 1,086 blocks, 3 and 2 runs 2,067 lines, 36.6-42.3 s    2,067 lines, 39.2-42.0 s
```

### Mutations verified red and reverted (9)

| mutation | reddened |
|---|---|
| no lock | `test_every_path_is_in_the_log` |
| the loser writes nothing; not marked in the table | the same and 2 more; `test_a_window_somebody_never_gave_back_..` |
| no line of its own once `left` | `test_a_path_opened_past_the_leaving_write_is_in_the_log`, both cells |
| a failed exec clears the count; a hash trusted past the leaving write | `test_a_path_opened_past_the_leaving_write_..` |
| the leaver without the lock writes nothing | `test_a_path_opened_while_the_process_leaves_is_in_the_log`, 3 cells and 1 more |
| a late counter unsaid | `test_an_open_counted_after_the_hooks_own_end_is_said` |
| the leaver empties without the lock | `test_a_path_opened_while_the_process_leaves_is_in_the_log[failed-exec-small]`, not in every run |

**Deviation:** nothing is counted in `dropped` for a lost race: the path is written. Residuals: a program with threads whose
filter kills `writev` ends at its first contended open, where it ended at a wrapped exit or a full window; a dying thread's long
write is a cut the reader says; a lock never given back costs a block per open where the sandbox has no table; a block of one
line costs the reader four times a line in a long block.
