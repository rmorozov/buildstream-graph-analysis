# UX-1440: the jobserver's two readers re-stream and re-pair the whole log, serially, after the report

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-1436 | **Found by:** the round 177 architect, shaping the fold after [the tail audit](../../audits/perf-snapshot-tail-2026-11-29.md); the owner's field runs pass `--jobserver` (round 178) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** test_the_jobserver_reads_come_from_the_shards.py

## Motivation

With `--jobserver` and a ledger, `main` called `read_jobserver_tool_pids` and
`read_pid_to_element` inside the `Plane 2 report` timed phase (UX-1438's
`jobserver readers` part). Each re-streamed and re-paired the whole raw log on
one core. The audit's `step.py` never called them, so the gap was unmeasured.

## Decomposition

Input classes: a pid recycled across sandboxes, closed in a different order
than it started; a pid whose last record is still open in two sandboxes; an
`unknown` element; hook and spine records of one process; a reused pid under a
new parent; 1 to 8 shards by pid and by sandbox, in workers or in process.
Journey: `bga snapshot --jobserver`'s `jobserver readers` part.

## Decision

```text
Route:     each shard taps the records it pairs and returns a JobserverReads (tool pids per element, max end per element, pid -> (rank, element)); the parent merges them and main reads finish() instead of streaming the log twice
Rejected:  two more workers running the readers - two more full parses of CPU; ranking open records by their START line - serial yields them in the order their keys were first seen
Files:     tools/bst_native_build_tracer.py (JobserverReads, shard_records, parse_records, FoldShards, load_and_summarize, main); docs/audits/perf-snapshot-tail-2026-11-29.md (step.py JOBSERVER=1); tests/unit/test_the_jobserver_reads_come_from_the_shards.py
Guard:     test_the_jobserver_reads_come_from_the_shards.py - the shard-derived three equal the serial readers' for 1..8 shards and for sandbox shards; no extra pass over the log; main calls neither reader
Mutation:  first record of a pid wins; merge keeping the first shard's pid; open rank by START line; a reader re-streaming in load_and_summarize; main calling the readers; ends not maxed; tool pids not unioned
```

### The interface (for a change of the shard protocol)

- `shard_records(path, shard, shards, join, reads=False)`: with `reads` a fifth
  element, the shard's `JobserverReads`, tapped from `stream_records`' output
  before it is packed. Without it the tuple is unchanged.
- `JobserverReads.add(record, rank)`, `.merge(other)`, `.finish() ->
  (tool_pids, element_ends, pid_to_element)`. Only `pids` is order-sensitive.
- **Rank** is the record's place in the serial pass's yield order, one int: the
  END's line (or the reusing START's) for a closed or reuse-opened record,
  `((_OPEN_AT + first START line of its key) << 40) | its START line` for one
  still open. Any partition that keeps a *key* (`invocation or element`, pid,
  src) in one shard merges to the serial last writer, because ranks are global
  line numbers and `merge` keeps the highest. A pid in several shards (one per
  sandbox) is the case it is built for. A rank is not `seq`: serial yields the
  open records in `open_by_key` order, which `seq` does not reproduce.
- The first START line per key is `born`, a dict in the shard, built only when
  `reads` is on.
- `parse_records(..., reads=True)` starts the worker job `reads`, sends each
  shard's reads to the parent in phase A's pickle as `extras`, into `FoldShards.reads`, and does a refused or failed share in
  process with `reads=True`; `load_and_summarize(jobserver_reads=obj)` fills
  `obj`.

## Required Fix

1. The instrument: `step.py JOBSERVER=1` times `main`'s `jobserver readers` part
   (the two readers on a tree that has them, the shards' reads on one that
   carries them) and prints a sha of the three answers.
2. `JobserverReads` and the tap in `shard_records`, the merge in
   `parse_records`, `load_and_summarize(jobserver_reads=)`, and `main` reading
   `finish()`. `read_pid_to_element` stays for the Broker's live refresh.

**Integration (round 178).** `MergedShards` is now `FoldShards.reads`, and "pid shards" is UX-1439's sandbox routing; the Outcome's report shas predate that merge, and 670810d6 carries UX-1439's re-baseline.

## Out of Scope

The ledger summaries (`tools/jobserver/ledger.py`), the Broker's live refresh,
and the shard protocol itself (UX-1439).

## Acceptance Test

On the audit's 2M log (and its 248,545-process one), `JOBSERVER=1 python3
step.py $S/big $S/p2m.log report`, interleaved pairs against `190339bc` with
`uptime` before each: the `jobserver readers` part falls to ≤ 5 s; the three
answers' sha and the report's sorted-key sha are unchanged.

## Outcome (round 178, 2026-11-30) — 🟢 Done

**Gap measured.** `190339bc`, `JOBSERVER=1 REPO=<tree> python3 step.py $S/big
$S/<log> report` (the audit's logs, spine on, four cores, UX-1436's
`genlog2.py` output), interleaved base/head pairs, `uptime` load before each:

```text
248,545 processes   base                    head (this row)
load (1 min)        4.91 5.96 4.47          5.70 4.81 4.70
jobserver readers   16.1 / 17.7 / 17.3 s    0.0 / 0.0 / 0.0 s
report              36.6 / 38.9 / 33.8 s    21.7 / 19.2 / 22.5 s
parent CPU          24.4 / 26.4 / 25.3 s    8.3 / 9.2 / 9.0 s
workers CPU         22.5 / 23.6 / 22.9 s    25.1 / 27.0 / 25.7 s

2,000,000           base                    head
load (1 min)        4.60 2.56               3.20 3.60
jobserver readers   143.5 / 135.8 s         0.0 / 0.0 s
report              255.8 / 257.4 s         113.0 / 140.7 s
parent CPU          194.6 / 186.4 s         53.5 / 49.9 s
workers CPU         174.7 / 181.6 s         197.0 / 191.4 s
parent VmHWM        1,176 / 1,176 MB        985 / 985 MB
worker max RSS      487 / 468 MB            631 / 634 MB
```

The two readers cost 136-144 s together at 2M, not the shaping's 100 s. `0.0`
is under 0.05 s: `finish()` and a dict comprehension over 26,404 pids.

**Close measured.** The final code, one run each, load 1.90:

```text
248,545   jobserver readers 0.0 s   report 15.5 s   VmHWM 217 MB   worker max 122 MB
2M        jobserver readers 0.0 s   report 116.7 s  VmHWM 985 MB   worker max 634 MB
```

Equality, base readers against the shards' reads, from `step.py`'s sha of
`[{element: sorted tool pids}, ends, {pid: element}]`, and the report's
sorted-key sha256, both unchanged (UX-1436's values):

```text
248,545   jobserver d1446843a85bb652 (4,202 pids)    report c99e90f0f33e9d9e
2M        jobserver 39b1c8d97f2ad629 (26,404 pids)   report eb7a8beef5ca2bd8
```

The guard compares the three dicts for equality, not a sha, on a held log and
`_log`'s random one for 1 to 8 shards (routed by sandbox since UX-1439), three sandbox shards, three worker
processes and a failed one. The held log holds the cases a serial last writer
and the other orders part on: pid 5 ends in two sandboxes and then opens in
both, the keys first seen a then b while the opens started b then a (serial:
`b.bst`; by START line: `a.bst`); pid 13 starts c, b, a and ends c, b, a; pid 9
ends in an `unknown` element.

| mutation | reddened |
|---|---|
| a pid's first record wins (`held is None` only) | equality, 24 failed |
| `merge` keeps the first shard's pid | the sandbox-shard clause, 3 failed |
| an open record ranked by its START line | equality, 13 failed |
| `read_pid_to_element(raw_log_path)` run in `load_and_summarize` | the pass count and the raising readers, 4 failed |
| `main` calling both readers again | the AST clause, 1 failed |
| ends not maxed across shards | equality, 11 failed |
| tool pids not unioned across shards | equality, 14 failed |
| every closed rank 0 | equality, 24 failed |
| the `_OPEN_AT +` term dropped from the open rank | the line-0 open clause, 2 failed |

**Deviation.** The header says `mechanical`, not the brief's `bounded`: a
Decision naming Files, a guard and a Mutation derives `mechanical`
(`dev_close_task.py --check`). Worker RSS rises 144-166 MB at 2M (487 -> 631 MB):
`born`, one first-START line per pairing key, which only a sandbox-sharded
merge needs for opens still open at the end; it is built only with `--jobserver`.
The fixtures' pid spaces are small (4,202 and 26,404 distinct pids) because
`genlog2.py` rebases pids per sandbox into one set of small numbers, so the
parent's merged `pids` dict is not stressed; `jobserver readers` is not measured
on a log of 2M distinct pids. Workers' CPU rises 2.6-3.5 s at 248,545 and 10-22 s
at 2M: the tap and `born`.

**Note (verifier).** Cheaper than the `born` dict, not implemented: an
`array('Q')` of first-START lines indexed by `open_by_key` ordinal, or no
`born` at all under the pid shards UX-1436 had, where local yield order is the serial one.
Either would cut the 487 -> 631 MB worker RSS. The `_OPEN_AT +` term needs a
guard of its own: the line-0 clause holds an open START on line 0.
