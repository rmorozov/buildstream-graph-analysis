# UX-3781: the pool-escape reader reads the whole raw log again, on one core

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-1438`'s closing reading, round 326 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_escapes_come_from_the_shards.py`

## Motivation

With `--jobserver`, `report_escapes` calls `read_jobserver_escapes`, which parses the raw log from its start after the shards have parsed it already. At 248,545 processes
the pass took 5.82 s of a 22.27 s `Plane 2 report` row, on one core (`pool escapes`, a real `bga snapshot` with a stub `bst`). It grows with the log, so
the captures that use the pool, which are the ones the tool advises, wait longest.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py` `report_escapes`, `shard_records`; the escape reader in `tools/native_trace/`
inputs: a log in one shard and in several; events in time order across shards; a capture without a ledger
track: judgement: the reader inside the shards, or beside them on a free core

## Required Fix

The escape reader takes its events from the pass that the shards already make, or runs beside it, and `jobserver_escapes` stays the same.

## Out of Scope

What counts as an escape.

## Acceptance Test

At 248,545 processes with `--jobserver auto` the `Plane 2 report` row is at least 4 s shorter than on `e9256cf33`, interleaved, and the report's sha256 is the same.

## Read before the design (2026-12-26, main `e9fc7c600`)

5.82 s was read on a log with no `jsauth=`, where the reader skips every END. On 237,059 processes in today's format, with a real ledger, the pass is 18 to 19 s of a
42 s report: 10 s of it is the parse, the rest the fold.

## Decision

```text
Route:     each fold shard feeds its own `pool_escapes.Fold` from the heads it parses, and the parent adds up settled folds
Feed:      `stream_trace_events` hands each parsed head to `feed_escapes`, before a shared pid is told apart; `read_jobserver_escapes` stays as the
           one-pass reader and calls the same function
Ledger:    each shard reads the ledger's relay rows itself and keeps its own sandboxes'
Idle:      when a sandbox was last written is a number of the whole log's hook lines, START and END, which every shard counts alike; the test
           is made at its next line as well as when it is dropped, so both answers are the log's and not the shard's. The limits stay, and
           the spine's lines age no sandbox, as today
Order:     elements by their sandbox's last line, an element's rows by pid
ENDs:      all are read; today those before the log's first `jsauth=` are skipped, which loses the CPU of a child that ended before it
Rejected:  a worker of its own: 18 s alone is longer than the shards take
           sandboxes by the shard's own line count: the rows then depend on the number of cores
Files:     tools/bst_native_build_tracer.py
           tools/native_trace/pool_escapes.py
           tests/unit/test_the_escapes_come_from_the_shards.py (new)
           tests/unit/test_the_escape_reader_folds_finished_subtrees.py
           tests/unit/test_analysis_memory_shape.py
Size:      about 160 lines
Guard:     the new file: a seeded log of interleaved sandboxes gives the same rows, residue and count for 1 to 8 shards as the one-pass reader, with idle and
           stale gaps, a ledger that binds, a shared shim pid, torn and spliced lines and a worker that dies; the raw log is opened once a shard
Mutation:  count the shard's own lines; feed the head after `own_sandbox`; keep the first shard's residue alone; drop the test at the next line
Class:     product
Invariant: a sandbox's rows are read from its own lines and the log's line numbers alone
Proof:     is this sandbox mine: `_route` on the raw `inv=`, as for the records
           is it stale: its last line's number and this one's, both the log's
           did every shard answer: a worker's phase-A pickle carries its fold; one that failed is parsed again here
Split:     with `UX-3782`
Question:  none
```

## Attacks

A breaker's pass over the design and its prototype, 2026-12-26: one new High. "Changed" is the design's answer above.

- 3,000 spine-only lines between a sandbox's last END and its next `make -j8`: main's rows - **High**, one escape lost; changed (`Idle:`)
- 140,000 spine-only lines while its processes are open: CPU and wall kept - failed; changed, the same cause
- limits of 6 and 40 lines, 1 to 8 shards: the rows, residue and count of one pass - held
- a ledger `inv` of 5, null, "", "none", a dict, a list, a lone surrogate: no raise, main's rows - held
- a worker dead in phase A: its escapes are read again, once - held
- a bare `MAKEFLAGS=-j` in several shards: the same first rows and count - held
- a capture with no `jsauth=`: null, at no more than main's cost - null held; the one-pass reader folds every END, 2.1 to 2.9 s against 1.3 to 1.5 s at 48,000 processes, accepted: `main` reads the shards' folds

## Outcome (round 331, 2026-12-26) — 🟢 Done

**The gap and the close, measured**, 237,059 processes in today's format with a real capture's ledger, interleaved, four cores, `docs/audits/data/round-331/`:

```text
$ python3 report_with_jobserver.py <tree> m250k.log <ledger>
e9256cf33    wall 45.6  49.1 s   of it the escapes 18.4  19.2 s   CPU 85.8  82.3 s
this         wall 24.8  35.2 s                      0.0   0.0 s   CPU 76.0  78.2 s
```

20.8 s and 13.9 s shorter, against the 4 s asked. The report without its escapes has the sha256 of the base (`de36253c6`), and the escapes hold the same
rows. Their order differs; see below.

### What a user sees that is new

- A child that ended before the log's first `jsauth=` keeps its CPU. One such log: `descendant_cpu_us` was null with 1 of 2 measured, and is 4,000,000 with 2 of 2.
- An element's escapes are listed by pid, and elements by when their sandbox last wrote. The rows themselves are the same.

### Mutations verified red and reverted (10)

Each reddens the file that `Guard:` names.

- the shard's own lines counted
- the test at the next line dropped
- the spine's lines counted, in a shard and in one pass
- the head fed after `own_sandbox`
- the first shard's residue alone
- the ledger's rows not told apart by shard
- a dead worker's lines read again without the escapes
- a second pass over the log
- an END before the first `jsauth=` skipped

### Deviation from the Acceptance Test

It asks for one sha256 of the whole report. The two changes above move it, so the guard compares the shards with the one-pass reader, for 1 to 8 shards.
Each shard reads the whole ledger: 1.25 s of CPU a shard at 400,000 rows, in [`UX-3860`](UX-3860-four-readers-of-the-report-still-pay-more-than-once-for-a-line.md).
