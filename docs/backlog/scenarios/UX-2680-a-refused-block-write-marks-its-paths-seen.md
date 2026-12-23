# UX-2680: a refused block write marks its paths seen, so a later read of them is never logged

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 251's breaker (attack 3) and its `exitrace` runs, 2026-12-22, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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
Route:     `write_window` writes first and marks after. The owner copies its arena into a private mapping, drops the
           paths already in the sandbox's table (a lookup, nothing stored), counts the lines the copy holds into
           `unique=`, and writes header and copy in one writev. Only a write that landed whole stores its paths in the
           table and its counters in `said`. A crash between the two, or two processes at once, writes a path twice, which
           the reader unions. With no memory for the copy, the arena goes out whole and nothing is marked.
           A write refused whole (the log not opened included) sets the owner's execute bit on the table's file, by
           `fchmodat`: no data block, so a full disk takes it, and it needs no table mapped. Each block write reads that
           bit; when set, the writev starts with a second header of its own with `unique=1` and no path under it. Today's
           reader takes that as a block cut short: it marks the element and counts it (`UX-1611`), with no reader change.
           The bit is cleared only after the write that said it landed whole. A short write needs no bit: the reader sees it.
           `map_seen_table` allocates with `fallocate` before it maps, by raw calls, and goes without a table when that
           is refused (UX-3000); the next write of the process asks again.
           `record_open` publishes a line and its newline in one release store, so a reader of `arena_used` beside a
           refill sees whole lines only.
Rejected:  a lost-count word in the table: a full disk is when there is no table; clearing the bit before the write: a kill
             between loses it; un-marking after a refusal: another process may have skipped its copy meanwhile;
           keeping the window for a retry: an exit has none; `ftruncate` where `fallocate` is missing: SIGBUS again, and a
             missing table only repeats paths; a new record name: `UX-2632`'s readers and the tracer (busy, PRs 470, 474)
Files:     tools/native_trace/hook.c, tests/unit/test_a_refused_block_is_said_and_marks_nothing.py,
           docs/design/areas/tools-native_trace.md
Size:      ~90 lines of C, ~200 of tests
Guard:     tests/unit/test_a_refused_block_is_said_and_marks_nothing.py - /dev/full as the first process's log, then a real
           one; RLIMIT_FSIZE for a short write; a full tmpfs under the table and under the log where mounts are allowed
Mutation:  mark before the write; drop the bit; clear it before the write, or never; mark after a short write;
           `ftruncate`; drop the stub; `said` stored on a refusal
Class:     product
Invariant: a path is in the table only if a whole block holding it is in the log. A refused block is said by the sandbox's
           next block that lands, or its bit is still set. The hook never raises a signal in the program it watches
Proof:     "did this block land?" - writev's own return against the bytes asked; only the caller reads it.
           "is this path logged?" - its hash in the table, stored only after the line above.
           "was a block refused here?" - the bit, set by the refused writer, cleared by the writer whose stub landed. One
             table is one sandbox, so one element: a bit set between another's stub and its clear names the element
             that stub already marked.
           "is this page backed?" - fallocate's 0, or a size only a finished fallocate gives the file
Residual:  no later block in the sandbox, and a START or END refused with opens off: UX-3001. The table's file could not be
           created at all (no inode): unsaid
Split:     one track, opus: hook.c is one function family
Question:  none
```

## Required Fix

A path whose block did not reach the log is logged by the next process that opens it, or the log says a block was lost.

## Out of Scope

The readers (`UX-2632`).

## Acceptance Test

The two `cat dep1` runs on an 8 KiB tmpfs: the second logs the path, or the element's set is marked cut. A mutation that
marks before the write reddens it.
