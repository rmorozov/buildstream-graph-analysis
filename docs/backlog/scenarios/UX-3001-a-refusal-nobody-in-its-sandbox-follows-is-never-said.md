# UX-3001: a refused record that no later process of its sandbox follows is never said

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2680 | **Found by:** `UX-2680`'s design, round 271, 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_refusal_nobody_follows_is_said.py`

## Motivation

`UX-2680` leaves an empty `opens-seen-<invocation>.refused` when a block is refused, and the sandbox's next block says so in the
log. When the disk stays full until that sandbox ends, no block follows: the file is there and nobody reads it, so the
element's read set is taken as whole. A START or END refused whole with `--trace-opens` off leaves no
mark at all.

## Decomposition

surfaces: the end of `run_traced_build` in `tools/bst_native_build_tracer.py` (the scratch still exists); `write_trace_line` in `tools/native_trace/hook.c`
inputs: a file left behind, one already said, none; a START refused with opens off
gap: the hook can only speak through the disk that refused it

## Decision

`Route:` the hook leaves its `.refused` file for a START or END too, and the shim names that file whether or not opens are traced. Before the raw log is copied out the tracer
appends for each such file the header the sandbox's next block would have written, `OPENS pid=0 ... unique=1` with no path; the reader counts it as one cut
block, unless that sandbox has one already. So a later `report` over the raw log says it too. An append that is refused, or a log with nothing in it, is a lost record of the raw log.
`Rejected:` a side list handed to the report: `bga report` over the raw log would not know.
`Files:` `tools/bst_native_build_tracer.py`, `tools/native_trace/hook.c`, `tools/native_trace/spine.c`, `tools/native_trace/bwrap_shim.py`
`Guard:` `tests/unit/test_a_refusal_nobody_follows_is_said.py`
`Mutation:` ignore the file; count one already said twice; the hook says nothing of a START; name the file only with opens
`Class:` product
`Invariant:` a record the log refused is said by the sandbox's next block or by the tracer, before the scratch goes
`Proof:` the real hook under `/dev/full` and a full tmpfs, START, END and OPENS each refused

## Attacks

Breaker, on the design (opus, 2026-12-26; 22 findings over the round's five rows), **new Highs: 0**. The design answers them.

1. **Medium · identity** - the refused pid has no row, so the note names nobody. A: every element is doubted.
2. **Medium · failed-write** - the sandbox can put a FIFO or a link at the file's name. A: only a regular file is read.
3. **Medium · proxy** - the note's pid 0 read as "this sandbox's log ends here", which withholds what follows. A: the tracer's note is exempt; the log's own cut end still counts.
4. **Medium · identity** - one pid, two sandboxes. A: each is marked.
5. **Medium** - the spine writes START and END too, and left no file. A: its `emit` leaves the same one.
6. **Low** - the disk refuses the note itself: the capture exits 1 where it passed. Kept: that is `UX-1827`'s rule for a lost record.
7. **Medium · unrun-mode**, on the join with `UX-3667` (no new High; main too) - with opens recorded a refused START or END counts as an `opens_blocks`, and `job_sizes_whole` read `trace_lines` alone. A: it reads both.

## Required Fix

The tracer reads those files before it drops its scratch, and counts each as a cut block of that sandbox's
element. A refused START or END is counted the same way.

## Out of Scope

What a block that landed says (`UX-2680`).

## Acceptance Test

A fake build whose last process has its block refused: the element is withheld from declared-vs-used and `unreadable` names it.
A mutation that ignores the file reddens it.

## Outcome

Closed in round 327, 2026-12-26. The real hook with its log on a full disk to the sandbox's end, main then this row:

```text
an OPENS block refused, nothing after   element judged on a cut read set   -> uncovered, named in `unreadable`
a START or END refused, opens off       no mark at all                     -> the `.refused` file, one cut record
a block said already                    1 cut block                        -> 1 cut block
```

160 test files name the hook: 6,752 cells, 6,692 passed, 27 failed. 19 are signal cells that a run started in the background cannot pass, for it ignores SIGINT and SIGHUP; run again
with both at their default they pass, as do five more, run alone. Two read the open task files of this round, one is `UX-3582`'s Deviation.

16 mutations, each red over a green baseline, over the file read, the note, its count, the cut end, the hook, the spine and the shim.
One was green at first, the cut end inside an OPENS block; it has cells now.

Deviation: `spine.c` is in the diff, which the design did not name. The fuzz of `test_the_opens_pass_holds_paths_as_ids.py` draws pids from 1: pid 0 is the tracer's own.
