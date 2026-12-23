# UX-2632: a torn last row in the invocation log kills the whole report

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** UX-2440's design pass (attack 14), 2026-12-22 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_torn_run_still_leaves_its_report.py`

## Motivation

`load_and_summarize` on an invocation log whose last row is cut raises `JSONDecodeError`, so a capture whose shim was
killed mid-write, or whose disk filled, loses its whole Plane 2 report. The samplers' readers beside it already skip a
torn line.

## Decomposition

surfaces: the invocation log's reader in `tools/bst_native_build_tracer.py`
inputs: a torn last row, a torn middle row, a log that is empty, a log that is whole
gap: one reader of a line-per-write log that does not tolerate a torn line

## Decision

One Decision for round 251's nine rows (`UX-1610`, `UX-1611`, `UX-1682`, `UX-1796`, `UX-1827`, `UX-1836`, `UX-2510`,
`UX-2632`, `UX-2650`): what a killed or full-disk run already wrote is read and copied out, and what is missing is said.

```text
Route:     Copy-out: each small copy and each status file is written in its own guard (`_book`), which names its error,
           keeps it and lets the next run (a KeyboardInterrupt still passes). Each is printed before anything is
           raised. Then `run_traced_build` raises `CaptureInterrupted`, else `RawLogRefused`, else `BookRefused` with
           the build's status; `main` then writes the report, keeps the build's own status in it, and returns 1 where
           the build returned 0. A copy cut part way removes its file (never a device). An fd limit is a failed copy.
           Reader start: `publish_raw_log` reports a callback that raises and returns; the log is published.
           `RawLogCompressor.start` keeps no unstarted thread, so the pass after the report compresses the log.
           Samplers: a refused `Thread.start` prints one line and leaves the sampler's file open with no thread.
           Invocation log: one reader, `read_json_rows(path) -> (rows, unreadable)`, read once for the report.
           Trace lines: a START/END whose number is not finite or is past 64 bits once scaled, which does not parse,
           or which lacks its newline is dropped and counted. A line is read from its last record head, so an append
           that ran on from a cut record is whole. `read_jobserver_escapes` drops the same lines.
           OPENS: a block is whole when `unique=` ended lines follow, none carrying another record's head. Else its
           whole paths are kept and its element is marked `cut`. A header cut after its element marks that element.
           A cut that names no element, and any cut START or END (one short write, so the disk was full and a block
           written then may have left nothing), marks every element. A mark withholds declared-vs-used.
           The report carries `unreadable` {trace_lines, opens_blocks, invocation_rows} when any is not 0, in one line.
           element-path: absent is `.`; the walk there skips dot directories and nested projects; no `project.conf`
           is no project. `bga blast` and `public_names` read a root path with no prefix.
Rejected:  Raising after all copies as a plain error (the row's words): a finished build still lost its report.
           Folding cut paths into `dropped`: its reason names the hook's budget. Dropping a cut block's whole paths:
           they were read. Marking only the element a cut names: the false verdict fell on its neighbour (attack 1).
Files:     tools/bst_native_build_tracer.py tools/bga_snapshot.py tools/bga_doctor.py bga/blast.py bga/plane2.py
           bga/disclosure.py bga/public_names.py
Guard:     test_a_torn_run_still_leaves_its_report.py (rows, lines, blocks); test_a_failed_copy_ends_no_other_copy.py
           (copies, reader start, samplers); test_an_undeclared_element_path_is_the_project_root.py
Mutation:  55, one per check named above, in the Outcome
Class:     product (R1, R4)
Invariant: Every book the shim wrote is copied unless its own copy failed, and a failure is named. No part of a cut
           record is read as a value, and no cut record goes uncounted. A sampler or a log reader that cannot start
           never changes whether the build runs.
Proof:     1. "Did this copy fail?" its own exception, kept in order. 2. "Did the build finish?" `returncode` is bound
           only by its wait. 3. "Is this block whole?" the header's `unique=` against ended lines; the hook writes both
           in one writev, a kernel cut leaves a prefix, and the next O_APPEND write starts with START, END or OPENS.
           4. "Is this line whole?" its newline (UX-1564) and its fields' range. 5. "Is each line counted once?" a
           parsed line reaches one shard (`_route`); a stub or a splice, which every shard reads, is counted by shard 0.
Modes:     interrupted, finished 0, finished non-zero; one shard, several; plain and gzipped log; --jobserver on, off
Question:  none
Model:     opus medium
Residual:  a block never written at all, on a disk that filled and cleared with no START or END cut, is not seen: the
           hook marks its paths seen first (UX-2680). A newline in a path, without the hook's shared seen table, loses
           the block's last path. The pool's own threads still start unguarded (UX-2681). Two cuts on one line are
           counted once.
```

## Attacks

### Design pass (breaker, opus, 2026-12-22): new Highs: 2

On main 7fcf16725's readers and hook, before the build. Each answer is what was built.

1. High · ordering · new · A splice hides the next block: `/usrOPENS pid=3 element=b.bst .. unique=2`, `/b1`, `/b2`
   inside a.bst's block. Main credits `/b1` to a.bst and reports b.bst's dependency unused with no element uncovered;
   the design marked a.bst only. Answer: the line is read again from the inner head, in both passes.
2. High · ordering · new · A cut that names no element, or the wrong one: `OPENS pid=3 element=b.b` run on by
   `START pid=9` matches a phantom `b.bSTART`. Answer: such a cut withholds every element.
3. High · failed-write · pre-existing · `keep_first_in_sandbox` marks paths seen before the `writev`: on a full 8 KiB
   tmpfs the first `cat dep1` was refused, and the second wrote `unique=0 dropped=0`. Answer: any cut START or END
   withholds every element; the hook's half is `UX-2680`, stated in the Residual.
4. Medium · ordering · new · A cut END run on by a START parses as an END, and the START is lost. Answer: as 1.
5. Medium · identity · new · Stubs go uncounted (`STAR`, `OPENS pid=2 elem`). Answer: `_is_a_stub`, in both passes.
6. Medium · capacity · new · A log whose only record is torn raises `EmptyTraceError`. Answer: not when lines were dropped.
7. Medium · failed-write · new · A short copy looks whole: 64 of 1,000 rows landed. Answer: its file is removed.
8. Medium · unrun-mode · new · The capture's 1 would read as the build's. Answer: the report keeps the build's status,
   and `bga snapshot` tells the two apart.
9. Medium · failed-write · new · The pool's three status files are outside the guards. Answer: each in its own.
10. Medium · identity · new · A failed copy may raise no OSError, and the note then reads `.filename`. Answer: wrapped.
11. Medium · capacity · new · `_copy_regular` answers "not a regular file" with no fd left. Answer: that raises.
12. Medium · unrun-mode · new · A `.` element path makes blast's prefix `./`. Answer: no prefix; `public_names` too.

Lows, answered in the build: a newline in a path is no cut; the head test wants `pid=`; a header needs its newline; a
row that is no object is counted; the thread is cleared on RuntimeError only; no `project.conf` is no project. The
eighteenth, the pool's own unguarded threads, is `UX-2681`.

Suspects read afterwards: a snapshot cut between a path and its newline (the block's own paths and the next record are
whole); an exit flush that races a refill (`UX-2680`). A gzipped log cut short still raises EOFError, and `bga snapshot`
publishes that file by rename only when it is whole.

## Required Fix

The three reads of that log in `tools/bst_native_build_tracer.py` (lines 2695, 10674, 10691) skip a row they cannot parse and the report counts the rows skipped.

## Out of Scope

How the shim writes its row.

## Acceptance Test

In the container: a log with a torn last row gives the report of its whole rows and says one row was unreadable; a
mutation that lets the error out reddens it.
