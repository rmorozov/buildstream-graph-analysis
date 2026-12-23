# UX-2680: a refused block write marks its paths seen, so a later read of them is never logged

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 251's breaker (attack 3) and its `exitrace` runs, 2026-12-22, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_refused_block_is_said_and_marks_nothing.py`

## Motivation

`write_window` in `tools/native_trace/hook.c` calls `keep_first_in_sandbox`, which marks each path in the sandbox's
shared table, and only then writes the block; the write's result is dropped. On a full disk the block is refused and
its paths stay marked, so the next process that opens them logs `unique=0 dropped=0` and the element's set reads whole
(8 KiB tmpfs, real hook, `cat dep1` twice with space freed between). `UX-2632` withholds the verdicts when a START or
END was cut as well; a disk that fills and clears between two of them is not seen.
START and END writes are dropped unsaid the same way: a tmpfs full for 1.2 s lost whole processes from a report that named
nothing (round 251's fourth pass). `UX-2682` says so only when a record of the capture's own was refused there.

The same function reads `arena_used` while another thread may be refilling the arena: `exitrace s` left a block with its
full `unique=` and one mangled line in 2 of 2,338 runs. No finished path was lost in either.

## Decomposition

surfaces: `write_window`, `keep_first_in_sandbox` in `tools/native_trace/hook.c`
inputs: `writev` refused, short, whole; a second process after space returns; an exit flush beside a refill
gap: paths are published as logged before they are

## Decision

```text
Amended:   (v3, after the code pass: 1 new High.) The copy lives in the window, the headers go out in pieces, and the
           table is mapped by the constructor, so a write adds no stack and no call.
           (v2, after the design pass: 3 new Highs.) The refusal is a file of its own, not a mode bit; a snapshot's counts.
Route:     `write_window` writes first and marks after. The owner copies its arena into the window's own second buffer, drops the
           paths already in the sandbox's table (a lookup, nothing stored), counts the lines the copy holds into
           `unique=`, and writes header and copy in one writev. Only a write that landed whole stores its paths in the
           table and its counters in `said`. A crash between the two, or two processes at once, writes a path twice, which
           the reader unions. With no table, or the
           buffer in use by another thread, the arena goes out whole and nothing is marked.
           Any block refused whole, an owner's or a snapshot's, the log not opened included, creates the empty file
           `<table>.refused`: a name takes no data block, so a full disk holds it. `openat`, which every window's write
           already calls; `mknodat` only when the process has no descriptor left. The file is never removed.
           A block written while that file exists starts with a second header of its own, `unique=1` and no path under
           it. Today's reader takes that as a block cut short: it marks the element and counts it (`UX-1611`), with no
           reader change. Once it has landed, a slot of the table says so and later blocks leave it out. A short write
           needs no file: the reader sees it. Its paths are not marked.
           `map_seen_table` allocates with a raw `fallocate` before it maps, unless the file already has its whole size,
           and goes without a table when that is refused (UX-3000). Only the constructor calls it: later the program may
           have a filter, no descriptor or no environment.
           `record_open` publishes a line and its newline in one release store, so a writer beside one recording
           thread copies whole lines only.
Rejected:  a mode bit on the table's file (v1): `fchmodat` is a new call, which a program's seccomp filter may kill, and
             clearing it could lose another's; a lost-count word in the table: a full disk is when there is no table;
           un-marking after a refusal: another process may have skipped its copy meanwhile; keeping the window for a
             retry: an exit has none; `ftruncate` where `fallocate` is missing: SIGBUS again, and a missing table only
             repeats paths; a new record name: `UX-2632`'s readers and the tracer (busy, PRs 470, 474)
Files:     tools/native_trace/hook.c, tests/unit/test_a_refused_block_is_said_and_marks_nothing.py,
           docs/design/areas/tools-native_trace.md
Size:      ~90 lines of C, ~230 of tests
Guard:     tests/unit/test_a_refused_block_is_said_and_marks_nothing.py - /dev/full as the first process's log, then a real
           one; RLIMIT_FSIZE for a short write; no descriptor left; a refused snapshot; a filter that kills on the calls
           a window's write does not make; a full tmpfs under the table and under the log
Mutation:  in the Outcome
Class:     product
Invariant: a path is in the table only if a whole block holding it is in the log. A refused block is said by the sandbox's
           next block that lands, or its file is there. A full disk under the table ends no program the hook watches
Proof:     "did this block land?" - writev's own return against the bytes asked; only the caller reads it.
           "is this path logged?" - its hash in the table, stored only after the line above, from the caller's own copy.
           "was a block refused here?" - the file, made by the refused writer and never removed. One table is one
             sandbox, so one element: a refusal after the said slot is set names an element the log already marks.
           "is this page backed?" - fallocate's 0, or the whole size, which only a finished fallocate gives (a refused
             one leaves 0 bytes on tmpfs, some on ext4)
Residual:  a copy-on-write file system, where a page written back needs a new block: UX-3004. A fork child whose write of its
           parent's window is refused is said, though the parent may write it later: a whole set read as cut. No later block in the sandbox, and a START or END refused with opens off: UX-3001. No name to be had (no
           inode, a read-only disk), or the writer killed between the refusal and the file: unsaid. `ulimit -f` ends a
           step: UX-3002. Two threads recording at once lose paths unsaid: UX-3003. A filter that kills on `mknodat` in
           a program with no descriptor left
Split:     one track, the session's own: hook.c is one function family
Question:  none
```

## Attacks

Breaker design pass on v1 (opus, 2026-12-23), **new Highs: 3**. "A:" is the answer.

1. High · unrun-mode · new · `fchmodat` under a seccomp filter kills the step, a healthy one clearing the bit included. A:
   no `chmod`; a refusal is a file made with `openat`.
2. High · failed-write · new · The bit has no file: the log never opened, no descriptor left, or `env -i` before the first
   write. A: its own file, `mknodat` at the fd limit, the path kept from the constructor.
3. High · ordering · new · A snapshot's refusal is not specified, and it may be the only copy. A: any refused block.
4. High · signal · pre-existing · Past `ulimit -f` the START write or the table's sizing raises SIGXFSZ: exit 153. A: UX-3002.
5. High · ordering · pre-existing · Threads opening at once lose whole paths with `dropped=0`: 9,090 of 80,000 at 4 x 1,000,
   1,036 of 6,400 at 8 x 40, 20 of 20 runs. The release store does not mend two writers. A: UX-3003.
6. Medium · ordering · new · Clearing a bit another process set. A: nothing is cleared.
7. Medium · capacity · pre-existing · An element name of 209 bytes overflows the header, and its block is never written.
   A: the names go out from where they are, at any length.
8. Medium · failed-write · new · A refused `fallocate` leaves 100 KiB on ext4. A: the whole size is the witness.
9. Low · unrun-mode · new · `chmod` refused. A: gone with it.
10. Low · signal · new · KILL between the refusal and its mark. A: Residual.
11. Low · failed-write · new · A line that is no record right after a lone stub hides it. A: accepted; every record starts
    with its name.

### Code pass 1 (breaker, opus, 2026-12-23, on dfa977afa): new Highs: 1

1. High · capacity · new · `write_window`'s frame grew from 608 to 2,336 bytes, and a handler that leaves on an 8,192-byte
   signal stack died. A: 624 bytes; `test_a_handler_on_a_small_stack_still_leaves`.
2. High · failed-write · pre-existing · On btrfs a full disk under the table still ends every step: SIGBUS in 5 of 5. A: UX-3004.
3. Medium · unrun-mode · new · `munmap` and the first writer's `fallocate` die under a filter that kills on them. A: neither
   is called after the constructor; the guard's filter kills on ten calls.
4. Medium · ordering · new · A fork child out of descriptors for a moment says its parent's window was lost. A: Residual.
5. Medium · ordering · new · `UX-2752`: a wrapper that reaps a helper, then execs into a fuse or a sandbox, counts the helper
   twice in the bound. A: fixed there.
6. Medium · unrun-mode · pre-existing · A fuse behind a wrapper named `buildbox-fuse` is not read or said. A: UX-3005.

Suspect, not reproduced in 200,000 signalled calls: an interrupted `fallocate` on tmpfs undoing another's untouched pages.

### Code pass 2 (breaker, opus, 2026-12-23, on 1362a3a84): new Highs: 0

7. Medium · ordering · new · `UX-2752`: a wrapper that reaped a helper and left between its listing and its settle took the
   helper's CPU out of the bound; 18 of 60,000 random trees. A: only what its row says is credited; 0 of 60,000.
8. Medium · ordering · new · `UX-2752`: a wrapper gone in the tick its fuse left counts the fuse twice. A: errs up; its Deviation.

Its five Lows are round 271's. **Code pass 3**, on 72787d025 alone: new Highs: 0; in 100,000 random trees the bound is never lower than
before. It filed UX-3006 (pre-existing) and one Low.

## Required Fix

A path whose block did not reach the log is logged by the next process that opens it, or the log says a block was lost.

## Out of Scope

The readers (`UX-2632`).

## Acceptance Test

The two `cat dep1` runs on an 8 KiB tmpfs: the second logs the path, or the element's set is marked cut. A mutation that
marks before the write reddens it.

## Outcome (round 271, 2026-12-23) — 🟢 Done

**Premise:** held: `/dev/full` as the first process's log, then a real one, logs `unique=0 dropped=0` and no path.

### The gap and the close, measured

```text
two `cat dep1`, the first refused      main  unique=0, element whole      here  dep1 logged, element cut by 1
the same, log on a full 64 KiB tmpfs   main  the same                     here  the same
1,500 processes, 200 common paths, 8 at once, 3 runs
  path lines in the log                main  203 203 203                  here  203 404 203
  wall                                 main  2.50 2.39 2.38 s             here  2.49 2.45 2.48 s
```

### Mutations verified red and reverted (15; UX-3000's 2 are its own)

| mutation | reddened |
|---|---|
| mark before the write | `.._is_logged_by_the_next_process_and_the_loss_is_said` and 2 more |
| mark after a short write | `test_a_short_block_marks_nothing` |
| no file on a refused write; on a refused open; on a snapshot's; at the fd limit | 5; 2; 1; 1 cells |
| no second header; one on every block after | 7; 1 cells |
| counters said on a refusal | `test_counters_a_refused_block_carried_are_said_later` |
| `chmod` at a refusal; `unlink` once said | `test_a_filter_that_kills_new_calls_kills_no_step` |
| `munmap` after a write | the same |
| 2 KiB more of stack | `test_a_handler_on_a_small_stack_still_leaves` |
| no path left out | `test_a_whole_log_says_no_loss_and_writes_each_path_once` |
| the newline outside the published length | 6 cells |

**Deviation:** "no finished path was lost" in the Motivation does not hold for two recording threads (UX-3003). Two
processes that write their first blocks at once both log the paths (404). The arena read beside a refill is copied once,
so a block's `unique=` and the marks are of the same bytes; the race has no guard of its own, nor has the flag on that
copy: left set, a process only repeats paths.
