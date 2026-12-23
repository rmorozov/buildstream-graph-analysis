# UX-1610: a short-written record is spliced onto the next process's record and read as one

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1564` | **Found by:** the round 188 `UX-1564` track, 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_torn_run_still_leaves_its_report.py`

## Motivation

`UX-1564` makes every reader refuse a hook record without its newline, which holds while the cut record is the
log's last line. When space frees after a short write, the next process's `O_APPEND` record lands on the cut
record's line, and the line reads as one record with the wrong command; the second record is lost. Measured with
`unshare -rm sh splice.sh $S hook.so` (tmpfs size=8k, a 4096-byte pad file, the log prefilled to 4001 bytes; a
`sh -c : make -j16 x…` record short-written at 4096, the pad removed, then `/bin/true second`):

```text
parse_trace_log: [('START', 'e.bst', '/bin/sh -c : maSTART pid=4752 ppid=4739 ts=472.676536339 element=b.bst
                   inv=none argv=whole cmd=/bin/true second'), ('END', 'b.bst', '/bin/true second')]
```

The same at `096c0fd03` and after `UX-1564`. A cut OPENS block, or a cut record followed by an OPENS block's
paths, splices the same way (`...-j1/usr/include/x.h`), and a path is not a head a reader can recognise.

## Decomposition

surfaces: the hook's record write (`tools/native_trace/hook.c` `write_trace_line`, `write_open_record`);
`stream_trace_events`, `read_jobserver_escapes`, the opens pass in `tools/bst_native_build_tracer.py`
guards: none
gap: a framed `cmd=` holding a second record head, or a path, is read as argv
track: judgement (refuse the line, split it at a second head, or make the hook's records self-delimiting)

## Decision

In [`UX-2632`](UX-2632-a-torn-invocation-row-kills-the-whole-report.md): one Decision for round 251.

## Required Fix

A line holding a cut record and another process's record is never read as one record with the other's text as
its command.

## Out of Scope

The short write itself (`UX-1564`); retrying the write.

## Acceptance Test

The splice above reads as no START for `e.bst` with that command, taken from `parse_trace_log` and
`stream_trace_events` over the file. Mutation: the new check removed (red).

## Outcome (round 251, 2026-12-23) — 🟢 Done

**Premise:** held: `e.bst` read as `/bin/sh -c : maSTART pid=4752 ...`, and the second record was lost.

### The gap and the close, measured

```text
splice.sh    main  e.bst runs b.bst's record, b.bst has no START    here  the START is b.bst's /bin/true, 1 record counted out
```

### Mutations verified red and reverted

The splice check removed, one splice only, and argv read as a splice: each reddens `test_a_torn_run_still_leaves_its_report.py`. The whole list is in `UX-2632`'s Outcome.

### Deviation from the Required Fix

None. A START cut just after a space in `cmd=` still takes the next record as its argv; every read set is then withheld.
