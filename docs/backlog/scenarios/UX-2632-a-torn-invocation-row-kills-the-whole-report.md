# UX-2632: a torn last row in the invocation log kills the whole report

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** UX-2440's design pass (attack 14), 2026-12-22 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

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
           the build returned 0. A failed book leaves no file, neither its half nor an earlier run's (never a device). An
           fd limit is a failed copy. The report names each in `lost_records`, and no figure is read from one: a lost
           ledger's are null or `unreadable`, as an unread one's are.
           Report: written beside its name and renamed whole, by the status files' writer (`_dump_whole`); refused, it is
           said, no earlier run's is left, the text still prints, exit 1. A pipe or a device is written in place. The
           `.gz` a snapshot makes after the report takes its name the same way.
           Reader start: `publish_raw_log` reports a callback that raises and returns; the log is published.
           `RawLogCompressor.start` keeps no unstarted thread, so the pass after the report compresses the log.
           Samplers: a refused `Thread.start` prints one line and leaves the sampler's file open with no thread.
           Invocation log: one reader, `read_json_rows(path) -> (rows, unreadable)`, read once for the report.
           Trace lines: a START/END whose number is not finite or is past 64 bits once scaled, which does not parse,
           or which lacks its newline is dropped and counted. A line is read from its last record head, so an append
           that ran on from a cut record is whole; a head is what the writers print (nine decimals, then `element=`), and one
           that starts a word of `cmd=` is argv. `read_jobserver_escapes` drops the same lines.
           OPENS: a block is whole when `unique=` ended lines follow, none carrying another record's head. Else its
           whole paths are kept and its element is marked `cut`. A header cut after its `inv=` marks that element.
           Every element is marked by: a cut that names none; a cut START or END (one short write, so the disk was
           full and a block written then may have left nothing); a cut the log ends in (the same, still full); a torn
           invocation row or a lost invocation log (its sandbox's opens keep a raw label); a record head in `cmd=`
           (argv, or a cut that fell on a space). A mark withholds declared-vs-used.
           Readers: `bga analyze` prints `unreadable` and `lost_records` and puts both in `plane2_coverage`. Lost decisions
           null every `joined`, `verdict` and `max_jobs` and advise no width; an unread ledger nulls all but a pin's.
           The report carries `unreadable` {trace_lines, opens_blocks, invocation_rows} when any is not 0, in one line.
           element-path: absent is `.`; the walk there skips dot directories and nested projects; no `project.conf`
           is no project. `bga blast` and `public_names` read a root path with no prefix.
Rejected:  Raising after all copies as a plain error (the row's words): a finished build still lost its report.
           Folding cut paths into `dropped`: its reason names the hook's budget. Dropping a cut block's whole paths:
           they were read. Marking only the element a cut names: the false verdict fell on its neighbour (attack 1).
Files:     tools/bst_native_build_tracer.py tools/bga_snapshot.py tools/bga_doctor.py tools/jobserver/ledger.py
           tools/vcpu/wrap.py bga/blast.py bga/cli.py bga/correlate.py bga/plane2.py bga/disclosure.py bga/schemas.py
           bga/public_names.py
Guard:     test_a_torn_run_still_leaves_its_report.py (rows, lines, blocks); test_a_failed_copy_ends_no_other_copy.py
           (copies, reader start, samplers); test_an_undeclared_element_path_is_the_project_root.py
Mutation:  114, one per check named above, in the Outcome
Class:     product (R1, R4)
Invariant: Every book the shim wrote is copied unless its own copy failed, and a failure is named. No part of a cut
           record is read as a value, and no cut record goes uncounted. A sampler or a log reader that cannot start
           never changes whether the build runs. No figure or verdict is read from an input known to be short.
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
           the block's last path. The pool's own threads still start unguarded (round 251's Lows). Two cuts on one line are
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
eighteenth, the pool's own unguarded threads, is a line in `docs/audits/round-251.md`.

Suspects read afterwards: a snapshot cut between a path and its newline (the block's own paths and the next record are
whole); an exit flush that races a refill (`UX-2680`). A gzipped log cut short still raises EOFError; `bga snapshot` publishes
one by rename (code pass, 10).

### Code pass (breaker, opus, 2026-12-23): new Highs: 2

On the merged head 434a0172c, a fake `bst` on real 8 to 64 KiB tmpfs, the real hook and spine. Answers as built after it.

1. High · failed-write · new · A torn row, or a lost invocation log, leaves a sandbox's opens under a raw label, and an
   element is given a false unused verdict. Answer: every element is withheld.
2. High · failed-write · new · A lost ledger is reported as measured zeros and a false pool escape. Answer: null or
   `unreadable: lost`, and no escapes.
3. High · failed-write · pre-existing · The disk fills in an OPENS block and stays full: the next element's block is
   refused whole and it reads as unused. Answer: a cut the log ends in withholds every element.
4. High · identity · pre-existing · A header cut inside `inv=` marks `x.bst`, not `j.bst:x.bst`. Answer: it names none.
5. Medium · failed-write · pre-existing · The report itself is torn on a full disk, and nothing prints. Answer: renamed
   whole, or said and printed.
6. Medium · identity · new · `grep 'END pid=77 ..'` is split into a record of its own. Answer: the writers' full head,
   and a head that starts a word of `cmd=` is argv.
7. Medium · failed-write · new · Half a decisions file is kept. Answer: `_book` removes it.
8. Medium · failed-write · partly pre-existing · An earlier run's file is read in place of the failed copy. Answer: as 7.
9. Medium · failed-write · new · The saved report never names what was lost. Answer: `lost_records`.
10. Medium · signal · pre-existing · A kill in `_compress_raw_log` leaves half a `.gz`, which readers prefer. Answer:
    renamed when whole.

Lows: the half book behind a link and `--no-inject`'s exit status are fixed; the record pass costs 0.69 s against 0.50 s
to 0.63 s for 67 MB of paths; the doctor says "could not start" of a probe whose record was lost, left as it is.

### Code pass 2 (breaker, opus, 2026-12-23, on 56684671d): new Highs: 1

1. High · unrun-mode · new · `bga analyze` reads a lost ledger or decisions file as "offered, not drawn" or "outside the
   pool", and may advise a width to a pinned element. Answer: `joined` and `verdict` are null, and no width is advised.
2. Medium · failed-write · new · A refused report leaves an earlier run's under its name. Answer: removed, as a book is;
   only the rewrite with resolved widths keeps the file, which is this run's.
3. Medium · failed-write · new · A pool that fails to stop beside a refused book is never said. Answer: said on stderr,
   and a `ModelRefusal` is raised as itself.
4. Medium · unrun-mode · new · A report sent to `/dev/fd/3` is refused. Answer: the status files' own writer, which now
   asks what the name is before it resolves it; it also keeps the mode and a long name, and clears up on an interrupt.

The verifier (opus, 434a0172c) added: two cuts in a row read as whole (each now marks its element, or every one);
`bga analyze` said nothing of dropped lines (one line on stderr, `plane2_coverage.unreadable` and `.lost_records`); a
lost diagnostics file read as "the shim ran 0 times" (now "not known"); `[Errno None]` on a refused stderr tree.

Lows left: a hard link to the report keeps the old bytes; a START cut just after a space in `cmd=` takes the next record
into its argv, with every set withheld and that process unsaid (4 of 104 cut points).

### Code pass 3 (breaker, opus, 2026-12-23, on 96917be85): new Highs: 0

No Medium either; passes 1 and 2 are closed. Three Lows, answered: a second cut of 1 to 5 bytes went unseen (any tail that
may start a head now marks every element); a half report in a directory not ours to write in stayed (now emptied); an
`OSError()` with no arguments broke the line that names the loss.

## Required Fix

The three reads of that log in `tools/bst_native_build_tracer.py` (lines 2695, 10674, 10691) skip a row they cannot parse and the report counts the rows skipped.

## Out of Scope

How the shim writes its row.

## Acceptance Test

In the container: a log with a torn last row gives the report of its whole rows and says one row was unreadable; a
mutation that lets the error out reddens it.

## Outcome (round 251, 2026-12-23) — 🟢 Done

**Premise:** held: one half-written row in the invocation log ended the report with a JSONDecodeError.

### The gap and the close, measured

```text
a torn last row                      main  JSONDecodeError    here  the report, "1 sandbox row(s)" left out
bga snapshot, 8 MiB tmpfs, 90 KB     main  a traceback        here  the report whole, the lost record named, exit 1
the same, 12 KB and 0 KB             main  a traceback        here  no report; where the complete trace is kept
a lost ledger, in bga analyze        first commit  held -> "offered, not drawn"    here  no verdict
67 MB of paths, the record pass      main  0.50 to 0.63 s     here  0.69 s
```

### Mutations verified red and reverted (114)

| checks removed or reversed | count | reddened |
|---|---|---|
| a row or a line that does not parse, its range, its count, a record run on from a cut one | 22 | `test_a_torn_run_still_leaves_its_report.py` |
| a cut block or header: its paths, its mark, a mark for every element, two cuts in a row | 24 | the same |
| what is published: `unreadable`, `lost_records`, `cut`, `bga analyze`'s line, disclosure | 9 | the same |
| each copy's guard, its removal, its message, samplers, the exit status, `bga snapshot`'s | 30 | `test_a_failed_copy_ends_no_other_copy.py` |
| a lost file: ledger, status, decisions, diagnostics, verdicts, advice | 11 | the same |
| the report: an earlier run's, the rewrite, a pipe, a long name, the archive | 10 | the same |
| `element-path` | 8 | `test_an_undeclared_element_path_is_the_project_root.py` |

A first list of 78 ran in single-process pytest beside a guard that was red with no mutation (`platform.platform()` asks
`uname` once a process, which the stand-in build could not answer); each was run again over a green baseline.

### Deviation from the Required Fix

Wider: the three reads are one, and a torn row also withholds every unused-dependency verdict, since its sandbox's opens
keep a raw label.
